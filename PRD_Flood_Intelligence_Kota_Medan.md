# PRODUCT REQUIREMENTS DOCUMENT (PRD)

## Integrated Flood Risk Monitoring & Early-Warning System

### Pilot: Kota Medan, Sumatera Utara

  -----------------------------------------------------------------------
  Informasi                           Detail
  ----------------------------------- -----------------------------------
  Nama produk                         Flood Intelligence Platform

  Versi dokumen                       1.0

  Status                              Draft untuk baseline pengembangan

  Tanggal                             15 Desember 2026

  Wilayah pilot                       Kota Medan, Sumatera Utara

  Deployment awal                     Local development, dilanjutkan VPS

  Pendekatan data                     Data sekunder terlebih dahulu;
                                      sensor pada fase lanjutan

  Tema antarmuka                      White theme

  Pengguna utama                      Analis, operator, administrator,
                                      pengambil keputusan
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 1. Ringkasan Eksekutif

Flood Intelligence Platform adalah sistem pemantauan dan analisis risiko
banjir berbasis geospasial untuk wilayah Kota Medan. Sistem
mengintegrasikan data penginderaan jauh, iklim, topografi, administrasi,
kejadian banjir, infrastruktur, serta data lapangan untuk membantu
pengguna memahami kondisi, mengidentifikasi indikasi genangan,
menganalisis paparan permukiman, dan mendukung proses peringatan dini.

Pengembangan dilakukan secara bertahap. Fase awal berfokus pada fondasi
data, dashboard geospasial, pemantauan curah hujan, visualisasi kejadian
banjir, deteksi indikasi genangan berbasis citra satelit, serta analisis
exposure. Kemampuan prediksi hidrologi/hidraulika dan peringatan dini
operasional dikembangkan setelah data observasi yang memadai tersedia
dan model tervalidasi.

Sistem bukan pengganti otoritas kebencanaan, prakiraan resmi, sensor
hidrologi, maupun survei lapangan. Informasi yang dihasilkan merupakan
dukungan analitis dan harus menampilkan sumber, waktu, resolusi, metode,
kualitas, serta status verifikasi.

### 1.1 Visi Produk

Menyediakan satu platform geospasial yang mengubah data kebencanaan dan
lingkungan menjadi informasi berbasis lokasi untuk mendukung monitoring,
analisis risiko, dan pengambilan keputusan terkait banjir di Kota Medan.

### 1.2 Tujuan Produk

1.  Mengintegrasikan berbagai sumber data banjir dalam satu platform.
2.  Menampilkan informasi curah hujan, topografi, tutupan lahan, sungai,
    dan kejadian banjir.
3.  Menyediakan eksplorasi layer geospasial yang interaktif.
4.  Mengidentifikasi indikasi genangan dari citra satelit dengan label
    dan validasi yang jelas.
5.  Mengestimasi paparan bangunan, penduduk, dan fasilitas penting.
6.  Menyediakan fondasi teknis untuk pemodelan banjir dan early warning.
7.  Menyediakan jejak data dan proses analisis yang dapat ditelusuri.

### 1.3 Bukan Tujuan MVP

-   Menggantikan peringatan resmi BPBD/BMKG atau instansi berwenang.
-   Menjamin prediksi banjir secara real-time.
-   Menghasilkan kedalaman genangan akurat tanpa model hidraulika dan
    data elevasi/penampang yang memadai.
-   Mengklaim semua area gelap pada citra radar sebagai genangan.
-   Mengendalikan sensor atau perangkat IoT pada fase pertama.
-   Menjadi sistem dispatch atau manajemen evakuasi penuh.

------------------------------------------------------------------------

## 2. Latar Belakang dan Permasalahan

Informasi yang diperlukan untuk memahami banjir sering tersebar di
berbagai sumber dan format, antara lain data curah hujan, citra satelit,
DEM, batas administrasi, jaringan sungai, laporan kejadian, data
penduduk, bangunan, dan infrastruktur. Tanpa integrasi, pengguna harus
mengumpulkan serta membandingkan data secara manual.

Kebutuhan utama yang hendak dijawab:

-   Di mana indikasi genangan atau kejadian banjir berada?
-   Bagaimana kondisi curah hujan pada periode tertentu?
-   Wilayah permukiman mana yang berpotensi terpapar?
-   Berapa estimasi bangunan, penduduk, dan fasilitas penting di area
    terpapar?
-   Apa sumber data dan kapan data tersebut diperbarui?
-   Seberapa kuat bukti dan tingkat validasi dari setiap informasi?
-   Informasi apa yang tersedia untuk mendukung penilaian dan
    peringatan?

------------------------------------------------------------------------

## 3. Ruang Lingkup Produk

### 3.1 Wilayah

Pilot mencakup wilayah administratif Kota Medan. Batas kota, kecamatan,
dan kelurahan harus berasal dari sumber yang dapat diverifikasi. Wilayah
analisis hidrologi dapat melampaui batas administratif apabila DAS yang
relevan melintasi wilayah kota.

### 3.2 Ruang Lingkup MVP

MVP mencakup:

1.  Dashboard overview.
2.  Map Explorer berbasis MapLibre.
3.  Pengelolaan layer dan metadata.
4.  Integrasi data DEM dan analisis terrain dasar.
5.  Integrasi data curah hujan historis/estimasi.
6.  Visualisasi citra Sentinel-1 dan hasil deteksi indikasi genangan.
7.  Visualisasi data kejadian banjir historis.
8.  Analisis exposure bangunan dan penduduk apabila dataset tersedia.
9.  Manajemen sumber data, status pemrosesan, dan kualitas data.
10. Autentikasi dan role pengguna dasar.

### 3.3 Ruang Lingkup Lanjutan

-   Pemodelan hidrologi menggunakan HEC-HMS.
-   Pemodelan hidraulika dan genangan menggunakan HEC-RAS 2D.
-   Pemodelan drainase perkotaan menggunakan EPA SWMM.
-   Integrasi sensor hujan, AWLR, dan IoT.
-   Prediksi operasional dan evaluasi performa model.
-   Notifikasi dan workflow persetujuan peringatan.
-   Integrasi sistem resmi instansi terkait.

### 3.4 Di Luar Ruang Lingkup

-   Pengadaan dan pemasangan sensor fisik pada MVP.
-   Survei topografi/penampang sungai secara menyeluruh.
-   Otomatisasi keputusan evakuasi.
-   Publikasi peringatan resmi tanpa otorisasi instansi.
-   Klaim kerugian ekonomi tanpa metodologi dan data pendukung.

------------------------------------------------------------------------

## 4. Pengguna dan Hak Akses

  -----------------------------------------------------------------------
  Peran                   Kebutuhan               Hak akses utama
  ----------------------- ----------------------- -----------------------
  Administrator           Mengelola sistem dan    Pengaturan, pengguna,
                          pengguna                seluruh data dan audit

  GIS/Data Analyst        Mengolah dan memeriksa  Layer, data, analisis,
                          data spasial            metadata, laporan

  Operator/Monitoring     Memantau kondisi dan    Dashboard, peta,
  Officer                 mencatat kejadian       kejadian, verifikasi
                                                  sesuai izin

  Decision Maker          Melihat ringkasan dan   Dashboard, peta,
                          laporan                 laporan, peringatan
                                                  yang diizinkan

  Public Viewer           Melihat informasi       Hanya layer dan
  (opsional)              publik                  informasi yang
                                                  dipublikasikan
  -----------------------------------------------------------------------

Prinsip akses: - Terapkan Role-Based Access Control (RBAC). - Aksi
sensitif harus tercatat dalam audit log. - Data internal dan data publik
harus dapat dibedakan. - Publikasi peringatan memerlukan role dan
persetujuan yang sesuai.

------------------------------------------------------------------------

## 5. Kebutuhan Fungsional

Prioritas menggunakan MoSCoW: **Must** wajib untuk MVP, **Should**
penting setelah fungsi inti, **Could** tambahan, dan **Later** untuk
fase lanjutan.

### FR-01 --- Authentication & User Management (Must)

-   Pengguna dapat login dan logout.
-   Sistem menyediakan role administrator, analyst, operator, dan
    viewer.
-   Administrator dapat mengelola pengguna dan role.
-   Session dan kredensial dikelola secara aman.
-   Akses API divalidasi di backend, bukan hanya disembunyikan di UI.

### FR-02 --- Dashboard Overview (Must)

Dashboard menampilkan: - Ringkasan jumlah kejadian banjir pada rentang
waktu terpilih, jika data tersedia. - Ringkasan curah hujan dari sumber
dan periode terpilih. - Status data terakhir diperbarui. - Ringkasan
indikasi genangan hasil penginderaan jauh. - Ringkasan exposure jika
hasil analisis tersedia. - Aktivitas pemrosesan data dan peringatan.

Ketentuan: - Jangan menampilkan angka placeholder seolah data aktual. -
Jika data belum tersedia, tampilkan status "Data belum tersedia". -
Setiap indikator harus menampilkan periode dan sumber data yang relevan.

### FR-03 --- Map Explorer (Must)

Peta utama menggunakan MapLibre GL JS dan menyediakan: - Navigasi, zoom,
pan, dan reset view. - Basemap switcher. - Layer manager dengan grup
layer. - Toggle visibilitas layer. - Pengaturan opacity. - Legend dan
color ramp. - Feature inspection untuk layer vector. - Pencarian wilayah
administratif. - Filter waktu untuk layer temporal jika didukung. -
Informasi metadata layer: nama, sumber, tanggal, resolusi, metode, dan
status verifikasi.

Grup layer awal: 1. Administrative Boundaries. 2. Rivers & Hydrology. 3.
Elevation & Terrain. 4. Rainfall. 5. Satellite Imagery. 6. Flood Events
& Detection. 7. Buildings & Population. 8. Risk & Exposure.

### FR-04 --- Data Catalog & Layer Management (Must)

-   Pengguna berwenang dapat melihat katalog dataset.
-   Setiap dataset memiliki nama, sumber, tipe, cakupan, resolusi,
    periode, tanggal akuisisi, tanggal pemrosesan, lisensi/ketentuan
    penggunaan, dan status kualitas.
-   Layer dapat diaktifkan/nonaktifkan dari peta.
-   Layer memiliki status: draft, processing, available, stale, failed,
    atau archived.
-   Sistem menyimpan riwayat pembaruan dan versi hasil olahan.
-   Layer yang gagal atau tidak valid tidak boleh dipublikasikan sebagai
    layer aktif.

### FR-05 --- Rainfall Monitoring (Must)

Sumber awal: - CHIRPS untuk analisis historis dengan resolusi spasial
regional. - GPM IMERG untuk estimasi curah hujan dengan resolusi
temporal lebih rapat. - Data stasiun BMKG sebagai pembanding/validasi
apabila dapat diperoleh.

Fitur: - Visualisasi curah hujan berdasarkan tanggal/periode. - Agregasi
harian, 3 hari, 7 hari, dan 30 hari jika sesuai dengan sumber. - Grafik
tren dan perbandingan periode. - Informasi resolusi, satuan, timestamp,
dan sumber. - Penanda bahwa produk satelit merupakan estimasi, bukan
pengukuran langsung di setiap lokasi.

### FR-06 --- Terrain Analysis (Must)

Sumber awal: - SRTM 30 m. - Copernicus DEM GLO-30, setelah pemeriksaan
ketersediaan dan lisensi.

Analisis: - Elevation. - Slope. - Hillshade. - Flow direction/flow
accumulation jika metode dan resolusi data mendukung. - Ringkasan
topografi per wilayah.

Catatan: - DEM global tidak otomatis menggambarkan elevasi permukaan
perkotaan secara rinci. - Flow accumulation dari DEM memerlukan
hydrological conditioning dan pemeriksaan kualitas. - Hasil terrain
analysis merupakan indikator fisik, bukan prediksi genangan.

### FR-07 --- Satellite Flood Detection (Must)

Sumber: - Sentinel-1 GRD melalui Google Earth Engine.

Alur: 1. Memilih tanggal kejadian atau periode analisis. 2. Mengambil
citra sebelum dan sesudah kejadian. 3. Melakukan preprocessing yang
sesuai. 4. Membandingkan backscatter dan mengidentifikasi kandidat
perubahan permukaan air. 5. Menggunakan mask/rujukan badan air permanen
bila sesuai. 6. Menghasilkan kandidat area genangan. 7. Menyimpan
metadata citra dan parameter analisis. 8. Memungkinkan analyst/operator
memverifikasi hasil.

Status hasil: - `satellite_detected`: kandidat terdeteksi dari citra. -
`under_review`: menunggu pemeriksaan. - `verified`: telah divalidasi
menggunakan bukti pendukung. - `rejected`: hasil tidak dianggap
genangan. - `unknown`: bukti tidak cukup.

Batasan: - Radar dapat mengalami false positive/false negative karena
bangunan, vegetasi, geometri radar, kelembapan, dan karakteristik
permukaan. - Deteksi satelit tidak selalu tersedia tepat saat kejadian
karena jadwal lintasan, kondisi data, dan proses akuisisi. - Hasil tidak
boleh otomatis dianggap sebagai laporan kejadian resmi.

### FR-08 --- Historical Flood Events (Must)

-   Menyimpan lokasi, waktu, sumber laporan, deskripsi, dan bukti
    kejadian.
-   Mendukung geometri titik, garis, atau poligon sesuai sumber.
-   Mencatat tingkat verifikasi dan petugas pemeriksa.
-   Menampilkan kejadian pada peta dan daftar.
-   Mendukung filter tanggal, kecamatan, kelurahan, dan status
    verifikasi.
-   Memisahkan laporan kejadian dari hasil deteksi satelit.

### FR-09 --- Exposure Analysis (Should)

Analisis yang direncanakan: - Building exposure melalui overlay poligon
indikasi genangan dengan footprint bangunan. - Population exposure
melalui overlay dengan dataset populasi yang sesuai. - Critical facility
exposure: sekolah, rumah sakit, puskesmas, dan fasilitas penting
lainnya. - Ringkasan hasil per kecamatan/kelurahan.

Setiap hasil harus menyimpan: - Periode dan layer bahaya yang
digunakan. - Sumber data bangunan/populasi/fasilitas. - Metode
overlay. - Tanggal analisis. - Resolusi dan keterbatasan data. - Status
validasi.

Exposure merupakan estimasi spasial. Hasil tidak boleh disebut jumlah
warga terdampak aktual tanpa data lapangan atau sumber terverifikasi.

### FR-10 --- Risk Assessment (Should)

-   Menggabungkan indikator bahaya, exposure, dan kerentanan jika data
    tersedia.
-   Menampilkan komponen dan bobot metode secara transparan.
-   Menyimpan versi metodologi.
-   Menghindari satu skor risiko yang tidak dapat dijelaskan.
-   Mengizinkan pengguna melihat alasan klasifikasi dan sumber input.

Susceptibility berbasis DEM/tutupan lahan harus diberi label sebagai
analisis kerentanan/indikasi topografis, bukan flood depth atau
probabilitas kejadian yang telah tervalidasi.

### FR-11 --- Forecasting & Model Results (Later)

-   Menampilkan hasil model hidrologi/hidraulika.
-   Menyimpan skenario hujan, asumsi, parameter, versi model, dan waktu
    simulasi.
-   Menampilkan debit, kedalaman, kecepatan, dan extent jika memang
    dihasilkan model.
-   Menampilkan rentang waktu prediksi dan tingkat ketidakpastian.
-   Menyimpan hasil validasi dan metrik performa.

Model tidak boleh dipublikasikan sebagai prediksi operasional sebelum
dikalibrasi dan divalidasi menggunakan data observasi yang memadai.

### FR-12 --- Early Warning Workflow (Later)

Status: - Draft. - Candidate. - Under Review. - Approved. - Published. -
Expired. - Cancelled.

Fitur: - Pembuatan kandidat peringatan dari aturan atau hasil model. -
Pemeriksaan dan persetujuan oleh petugas berwenang. - Pencatatan alasan,
sumber, wilayah, masa berlaku, dan tingkat urgensi. - Riwayat perubahan
status. - Integrasi notifikasi setelah mekanisme persetujuan dan
otorisasi ditetapkan.

Sistem merupakan alat bantu. Peringatan resmi mengikuti kewenangan dan
prosedur instansi terkait.

### FR-13 --- Data Processing Jobs (Must)

-   Menjalankan proses GEE dan GIS sebagai background job.
-   Menampilkan status queued, running, completed, failed, atau
    cancelled.
-   Menyimpan parameter, waktu mulai/selesai, log, dan pesan kesalahan.
-   Mendukung retry yang aman dan tidak menghasilkan duplikasi.
-   Menyimpan output dan metadata.
-   Memisahkan proses berat dari request interaktif pengguna.

### FR-14 --- Reporting & Export (Should)

-   Ekspor ringkasan dan tabel ke CSV.
-   Ekspor geometri ke GeoJSON bila sesuai.
-   Ekspor laporan PDF pada fase lanjutan.
-   Laporan harus mencantumkan tanggal, sumber data, metode, dan
    keterbatasan.

### FR-15 --- Audit & Data Quality (Must)

-   Mencatat aktivitas pengguna penting.
-   Memeriksa nilai kosong, duplikasi, geometri invalid, CRS, rentang
    tanggal, dan konsistensi atribut.
-   Mencatat data freshness.
-   Menyediakan indikator kualitas dan status validasi.
-   Tidak menghapus jejak data lama ketika dataset diperbarui.

------------------------------------------------------------------------

## 6. Kebutuhan Non-Fungsional

### 6.1 Performance

-   Dashboard awal harus memprioritaskan pemuatan ringkasan dan peta
    dasar.
-   Layer berat dimuat sesuai kebutuhan (lazy/on-demand).
-   Gunakan tile service dan caching untuk raster.
-   Hindari mengirim raster resolusi penuh ke browser.
-   Operasi spasial berat dijalankan secara asynchronous.
-   Target waktu respons API ringan: p95 ≤ 2 detik pada lingkungan uji
    yang disepakati, tidak termasuk proses analisis berat dan transfer
    file besar.
-   Target performa peta ditetapkan melalui pengujian pada volume data
    dan perangkat yang realistis.

### 6.2 Availability & Recovery

-   Backup database terjadwal.
-   Uji prosedur restore.
-   Monitoring kesehatan service.
-   Logging terpusat.
-   Dokumentasi recovery.
-   Target uptime produksi ditetapkan setelah kebutuhan operasional dan
    anggaran disepakati.

### 6.3 Security

-   HTTPS untuk seluruh akses publik.
-   Secret dan credential hanya berada di server.
-   Jangan menaruh service account Google Earth Engine di frontend.
-   Terapkan least privilege untuk akun cloud.
-   Batasi akses database dari jaringan publik.
-   Validasi input dan otorisasi pada backend.
-   Terapkan rate limiting untuk endpoint sensitif.
-   Audit aktivitas administratif dan publikasi peringatan.

### 6.4 Usability & Accessibility

-   White theme sebagai tema default.
-   Layout responsif untuk desktop, tablet, dan mobile.
-   Kontras teks dan status harus terbaca.
-   Status tidak hanya dibedakan melalui warna; gunakan label/ikon.
-   Peta menyediakan legenda dan penjelasan simbol.
-   Tampilkan waktu pembaruan dan sumber data.
-   Sediakan empty state, loading state, error state, dan data
    unavailable state.

### 6.5 Maintainability

-   Pisahkan frontend, API, GIS processing, dan konfigurasi
    infrastruktur.
-   Gunakan migration database.
-   Gunakan automated tests.
-   Dokumentasikan dataset dan proses.
-   Gunakan environment terpisah untuk local, staging, dan production.

------------------------------------------------------------------------

## 7. Data Inventory Awal

Daftar ini merupakan inventaris awal yang perlu diverifikasi sebelum
implementasi. Ketersediaan koleksi, band, periode, lisensi, resolusi
efektif, dan akses harus diperiksa di katalog sumber.

  ---------------------------------------------------------------------------------------
  Kebutuhan         Kandidat sumber/dataset         Penggunaan          Status awal
  ----------------- ------------------------------- ------------------- -----------------
  Elevation         USGS/SRTMGL1_003                DEM, slope, terrain Perlu verifikasi

  Elevation         COPERNICUS/DEM/GLO30            DEM alternatif      Perlu verifikasi

  Rainfall          UCSB-CHC/CHIRPS/V3/DAILY_SAT    Hujan historis      Perlu verifikasi

  Rainfall          NASA/GPM_L3/IMERG_V07           Estimasi hujan      Perlu verifikasi
                                                    temporal rapat      

  Radar             COPERNICUS/S1_GRD               Deteksi kandidat    Perlu verifikasi
                                                    genangan            

  Optical           COPERNICUS/S2_SR_HARMONIZED     Tutupan/perubahan   Perlu verifikasi
                                                    lahan               

  Land cover        ESA/WorldCover/v200             Kelas tutupan lahan Perlu verifikasi

  Land cover        GOOGLE/DYNAMICWORLD/V1          Klasifikasi tutupan Perlu verifikasi
                                                    lahan temporal      

  Water history     JRC/GSW1_4/GlobalSurfaceWater   Air permukaan       Perlu verifikasi
                                                    historis            

  Administrative    BIG/Pemko/BPS                   Batas kota,         Perlu diperoleh
  boundary                                          kecamatan,          
                                                    kelurahan           

  Rivers            BIG/BBWS/instansi terkait       Jaringan sungai     Perlu diperoleh

  Flood events      BPBD/BNPB/Pemko                 Kejadian banjir     Perlu diperoleh

  Rain gauge        BMKG/instansi terkait           Validasi hujan      Perlu diperoleh

  Water             BBWS/AWLR                       Kalibrasi model     Perlu diperoleh
  level/discharge                                                       

  Drainage          Pemko/instansi teknis           Model drainase      Perlu diperoleh

  Buildings         Pemko/OSM/sumber terverifikasi  Exposure bangunan   Perlu diperoleh

  Population        BPS/WorldPop/GPW sesuai         Exposure penduduk   Perlu diperoleh
                    kebutuhan                                           

  Critical          Pemko/OSM/sumber terverifikasi  Exposure fasilitas  Perlu diperoleh
  facilities                                                            
  ---------------------------------------------------------------------------------------

### 7.1 Prinsip Penggunaan GEE

Google Earth Engine digunakan untuk: - Mengakses koleksi penginderaan
jauh dan iklim yang tersedia. - Melakukan filtering spasial dan
temporal. - Melakukan preprocessing dan analisis raster. - Menghasilkan
tile untuk eksplorasi/visualisasi. - Mengekspor hasil analisis ke
penyimpanan eksternal.

Leafmap dapat digunakan sebagai toolkit Python untuk eksplorasi,
prototyping, dan validasi visual layer GEE. Dashboard produksi
menggunakan MapLibre GL JS secara langsung agar UI dan workflow aplikasi
tetap terkontrol.

### 7.2 Prinsip Resolusi dan Validitas

-   Resolusi dataset harus selalu ditampilkan atau tersedia pada
    metadata.
-   Dataset hujan regional tidak boleh diinterpretasikan sebagai
    pengukuran presisi pada setiap permukiman.
-   DEM global tidak selalu cukup untuk pemodelan genangan perkotaan.
-   Citra optik dapat terganggu awan.
-   Citra radar memiliki keterbatasan deteksi di lingkungan perkotaan.
-   Data populasi berbasis grid merupakan estimasi, bukan pencacahan
    warga aktual pada waktu kejadian.

------------------------------------------------------------------------

## 8. Arsitektur Teknis

### 8.1 Baseline Stack

  -----------------------------------------------------------------------
  Layer                   Teknologi               Tanggung jawab
  ----------------------- ----------------------- -----------------------
  Frontend                Next.js App Router +    Web application
                          TypeScript              

  UI                      Tailwind CSS +          Design system
                          shadcn/ui               

  Map                     MapLibre GL JS          Interactive mapping

  GIS exploration         Leafmap MapLibre        Prototyping dan
                                                  analisis eksploratif

  Backend                 Python FastAPI          REST API dan business
                                                  logic

  Database                PostgreSQL + PostGIS    Data spasial dan
                                                  transaksional

  Raster storage          S3-compatible/Object    GeoTIFF/COG dan artefak
                          Storage                 

  Raster serving          TiTiler                 Raster tile endpoints

  GIS processing          GeoPandas, Rasterio,    Analisis spasial
                          GDAL, Shapely           

  EO processing           Google Earth Engine     Data satelit dan iklim

  Background jobs         Worker + Redis atau     Job asynchronous
                          mekanisme antrean       
                          setara                  

  Container               Docker Compose          Local dan deployment

  Reverse proxy           Caddy atau Nginx        TLS dan routing

  Source control          GitHub                  Version control

  Production              VPS                     Hosting aplikasi awal
  -----------------------------------------------------------------------

### 8.2 Arsitektur Logis

``` text
                    DATA SOURCES
       ┌───────────────────────────────────┐
       │ GEE │ BMKG │ BPBD │ BIG │ BPS     │
       │ BBWS │ OSM │ Pemko │ Field Data   │
       └─────────────────┬─────────────────┘
                         │
             ┌───────────▼───────────┐
             │ Acquisition & ETL     │
             │ GEE / Python Workers  │
             └───────────┬───────────┘
                         │
             ┌───────────▼───────────┐
             │ Validation & Process  │
             │ Raster / Vector / QA  │
             └───────────┬───────────┘
                         │
          ┌──────────────┴──────────────┐
          │                             │
 ┌────────▼────────┐          ┌─────────▼────────┐
 │ Object Storage  │          │ PostgreSQL       │
 │ GeoTIFF / COG   │          │ + PostGIS        │
 └────────┬────────┘          └─────────┬────────┘
          │                             │
 ┌────────▼────────┐          ┌─────────▼────────┐
 │ TiTiler         │          │ FastAPI          │
 │ Raster Tiles    │          │ REST API         │
 └────────┬────────┘          └─────────┬────────┘
          │                             │
          └──────────────┬──────────────┘
                         │
                ┌────────▼────────┐
                │ Next.js         │
                │ MapLibre GL JS  │
                │ White Theme UI  │
                └─────────────────┘
```

### 8.3 Local Development

Pengembangan pertama dilakukan di komputer lokal menggunakan Docker
Compose.

Service minimal: - `web`: Next.js. - `api`: FastAPI. - `db`:
PostgreSQL + PostGIS. - `redis`: antrean job bila digunakan. - `worker`:
pemrosesan GIS asynchronous. - `titiler`: raster tile service.

GEE tetap merupakan layanan cloud eksternal. Local development
memerlukan autentikasi GEE yang aman melalui konfigurasi server-side.

### 8.4 Production Deployment

Baseline awal yang disarankan: - VPS Ubuntu LTS. - Docker Compose. -
Reverse proxy Caddy/Nginx. - HTTPS. - Database dengan volume persisten
dan backup. - Raster besar disimpan pada object storage. - Worker
terpisah dari request web. - Monitoring log dan resource.

Vercel bersifat opsional untuk hosting frontend Next.js. Tidak wajib
digunakan. Jika seluruh aplikasi ditempatkan di VPS, Next.js dapat
dijalankan melalui Node.js atau container. Keputusan final deployment
ditetapkan berdasarkan biaya, beban, kebutuhan operasional, dan hasil
uji.

### 8.5 Environment

  Environment   Tujuan
  ------------- --------------------------------------
  Local         Pengembangan dan pengujian developer
  Staging       Uji integrasi pada lingkungan cloud
  Production    Operasional aplikasi

Credential dan data sensitif tidak boleh dimasukkan ke repository.

------------------------------------------------------------------------

## 9. Rancangan Database Konseptual

Gunakan PostgreSQL + PostGIS. Nama tabel berikut merupakan baseline
konseptual dan perlu disesuaikan saat physical schema dibuat.

### 9.1 Administrative & Reference Data

-   `administrative_areas`: batas kota, kecamatan, kelurahan.
-   `rivers`: jaringan sungai dan atribut.
-   `critical_facilities`: fasilitas penting.
-   `buildings`: footprint bangunan.
-   `population_grids`: data populasi berbasis grid.

### 9.2 Data Catalog

-   `datasets`: definisi sumber dataset.
-   `data_assets`: file/asset hasil akuisisi.
-   `map_layers`: konfigurasi layer yang dapat ditampilkan.
-   `processing_jobs`: pekerjaan akuisisi dan analisis.
-   `processing_logs`: log tiap pekerjaan.
-   `data_quality_checks`: hasil pemeriksaan kualitas.

### 9.3 Monitoring & Event

-   `rainfall_observations`: observasi/estimasi curah hujan.
-   `flood_events`: laporan kejadian banjir.
-   `flood_detections`: hasil deteksi satelit.
-   `flood_detection_reviews`: pemeriksaan/verifikasi hasil.
-   `water_level_observations`: data muka air jika tersedia.
-   `discharge_observations`: data debit jika tersedia.

### 9.4 Analysis & Warning

-   `analysis_runs`: metadata hasil analisis.
-   `exposure_results`: hasil exposure.
-   `risk_assessments`: hasil penilaian risiko.
-   `model_runs`: hasil simulasi/prediksi.
-   `warnings`: data peringatan.
-   `warning_approvals`: persetujuan peringatan.
-   `warning_history`: histori status peringatan.

### 9.5 Identity & Audit

-   `users`.
-   `roles`.
-   `user_roles`.
-   `audit_logs`.

Prinsip database: - Gunakan primary key yang konsisten. - Simpan
geometri vector dengan SRID yang eksplisit. - Gunakan GiST index untuk
kolom geometri. - Simpan raster besar sebagai COG/object storage;
database menyimpan metadata dan URI. - Gunakan timestamp dengan
timezone. - Simpan source lineage dan versi metode analisis. - Hindari
menyimpan duplikasi raster besar dalam database transaksional.

------------------------------------------------------------------------

## 10. UX/UI Requirements

### 10.1 Design Direction

Nama arah desain: **Modern Geospatial Intelligence --- Light
Interface**.

Karakter: - Clean, minimal, profesional. - White theme sebagai
default. - Map menjadi elemen utama pada halaman eksplorasi. - Informasi
disusun berdasarkan prioritas keputusan. - Tidak terlalu banyak kartu
KPI. - Layer dan legenda mudah ditemukan. - Status data dan waktu
pembaruan selalu terlihat.

### 10.2 Design Tokens

  Token            Value
  ---------------- -----------
  Background       `#FFFFFF`
  Surface          `#F8FAFC`
  Primary text     `#0F172A`
  Secondary text   `#64748B`
  Primary accent   `#2563EB`
  Border           `#E2E8F0`
  Success          `#16A34A`
  Warning          `#D97706`
  Danger           `#DC2626`
  Font             Inter

Gunakan warna status dengan label teks. Jangan hanya mengandalkan warna
untuk membedakan kategori.

### 10.3 Navigation

1.  Overview.
2.  Map Explorer.
3.  Rainfall Monitoring.
4.  Flood Detection.
5.  Flood History.
6.  Risk Assessment.
7.  Forecasting.
8.  Early Warning.
9.  Data Management.
10. Administration.

Menu Forecasting dan Early Warning dapat disembunyikan atau diberi
status "Coming later" sebelum kapabilitasnya tersedia.

### 10.4 Map Interaction

-   Layer manager berbasis grup.
-   Opacity control.
-   Basemap selector.
-   Legend dinamis.
-   Date/time filter.
-   Feature inspector.
-   Search lokasi.
-   Scale bar dan north indicator bila diperlukan.
-   Loading dan error state untuk setiap layer.
-   Metadata panel.

------------------------------------------------------------------------

## 11. API Requirements

Prefix: `/api/v1`

  Method   Endpoint                          Deskripsi
  -------- --------------------------------- ---------------------------
  GET      `/overview`                       Ringkasan dashboard
  GET      `/areas`                          Batas administrasi
  GET      `/layers`                         Katalog layer
  GET      `/layers/{id}`                    Detail layer dan metadata
  GET      `/rainfall`                       Data curah hujan
  GET      `/flood-events`                   Histori kejadian
  GET      `/flood-detections`               Hasil deteksi satelit
  GET      `/exposure`                       Hasil exposure
  GET      `/risk-assessments`               Hasil analisis risiko
  GET      `/model-runs`                     Hasil model
  GET      `/warnings`                       Daftar peringatan
  POST     `/data-imports`                   Memulai import data
  POST     `/processing-jobs`                Membuat job pemrosesan
  GET      `/processing-jobs/{id}`           Status job
  POST     `/flood-detections/{id}/review`   Verifikasi hasil deteksi

Ketentuan API: - Gunakan pagination untuk daftar besar. - Gunakan filter
spasial dan temporal yang terkontrol. - Validasi input dan hak akses. -
Gunakan response schema konsisten. - Operasi panjang menggunakan job ID,
bukan menahan request. - Endpoint tile dapat dilayani TiTiler atau
provider tile yang sesuai.

------------------------------------------------------------------------

## 12. Roadmap Pengembangan

Estimasi untuk tim kecil yang mengerjakan frontend, backend, dan GIS.
Jadwal dapat berubah sesuai ketersediaan data, kompleksitas validasi,
dan kapasitas tim.

  ------------------------------------------------------------------------------
  Fase                          Estimasi Fokus                  Deliverable
  ---------------- --------------------- ---------------------- ----------------
  0\. Preparation               1 minggu PRD, data inventory,   Dokumen baseline
                                         design, arsitektur     

  1\. Foundation                2 minggu Repo, Docker, API,     Aplikasi lokal
                                         PostGIS, auth          

  2\. Dashboard &               2 minggu White theme, MapLibre, Dashboard
  Map                                    layer manager          interaktif

  3\. GEE Pipeline              2 minggu DEM, hujan, Sentinel,  Data pipeline
                                         export                 

  4\. Flood                     2 minggu Rainfall, event, flood Monitoring MVP
  Monitoring                             detection              

  5\. Exposure                  2 minggu Bangunan, penduduk,    Exposure
                                         fasilitas              analysis

  6\. Prediction               3+ minggu HEC-HMS/HEC-RAS/SWMM   Prototype model
  Prototype                              sesuai data            

  7\. Early                    2 minggu+ Workflow, staging,     Operational
  Warning &                              production             pilot
  Deployment                                                    
  ------------------------------------------------------------------------------

MVP geospasial ditargetkan pada fase 0--5. Fase prediksi dan peringatan
operasional memerlukan data dan validasi tambahan sehingga tidak
dijanjikan selesai hanya berdasarkan estimasi MVP.

------------------------------------------------------------------------

## 13. Acceptance Criteria MVP

MVP dinyatakan memenuhi baseline apabila:

### Platform

-   Aplikasi dapat dijalankan secara lokal dengan dokumentasi.
-   Frontend dan backend terhubung.
-   Login dan role dasar berfungsi.
-   Database PostGIS berjalan dan memiliki migration.
-   Peta MapLibre dapat menampilkan wilayah Kota Medan.

### Data

-   Batas administrasi tersedia dan sumbernya tercatat.
-   Minimal satu dataset DEM dapat ditampilkan.
-   Dataset curah hujan dapat ditampilkan dengan periode dan sumber.
-   Citra Sentinel-1 dapat ditampilkan untuk tanggal yang tersedia.
-   Metadata dan status pembaruan dapat dilihat.
-   Dataset yang belum tersedia tidak diganti dengan data palsu.

### Analysis

-   Terrain analysis dasar tersedia.
-   Kejadian banjir historis dapat divisualisasikan jika sumber
    tersedia.
-   Kandidat genangan memiliki status verifikasi.
-   Exposure dapat dihitung jika data bangunan/populasi tersedia.
-   Hasil analisis dapat ditelusuri ke sumber dan metode.

### Quality & Operations

-   Error processing tercatat.
-   Job memiliki status.
-   Data quality checks tersedia.
-   Backup database diuji.
-   Credential tidak tersimpan di frontend atau repository.
-   UI memiliki loading, empty, error, dan unavailable states.

------------------------------------------------------------------------

## 14. Risiko dan Mitigasi

  -----------------------------------------------------------------------
  Risiko                  Dampak                  Mitigasi
  ----------------------- ----------------------- -----------------------
  Data kejadian banjir    Validasi terbatas       Bangun kerja sama dan
  tidak lengkap                                   catat confidence

  Data drainase tidak     Model urban drainage    Mulai dari terrain dan
  tersedia                tertunda                sungai

  DEM resolusi kurang     Analisis detail         Cari DEM lokal/survei
                          terbatas                untuk lokasi prioritas

  Curah hujan satelit     Bias estimasi           Bandingkan dengan
  tidak mewakili lokal                            stasiun hujan

  Sentinel-1 false        Salah interpretasi      Validasi dan tampilkan
  positive                genangan                confidence/status

  Kuota atau biaya GEE    Pipeline terhambat      Caching, batching, dan
                                                  jadwal proses

  Raster berukuran besar  Storage dan performa    COG dan object storage

  VPS kehabisan resource  Gangguan layanan        Monitoring, worker
                                                  terpisah, scaling

  Model tidak tervalidasi Prediksi menyesatkan    Batasi ke prototype dan
                                                  tampilkan
                                                  ketidakpastian

  Peringatan tanpa        Risiko operasional      Approval workflow dan
  otorisasi                                       RBAC
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 15. Asumsi dan Keputusan yang Masih Terbuka

Keputusan baseline yang sudah ditetapkan: - Wilayah pilot: Kota Medan. -
Fokus: permukiman dan wilayah terdampak. - Data awal: data sekunder. -
Sensor: fase lanjutan. - Deployment: local development terlebih dahulu,
lalu VPS. - White theme sebagai tema utama. - Next.js + MapLibre GL JS
untuk frontend. - FastAPI untuk backend. - PostgreSQL + PostGIS untuk
data spasial. - GEE untuk Earth observation processing. - Leafmap untuk
eksplorasi dan prototyping geospasial.

Hal yang perlu dikonfirmasi sebelum production: 1. Provider VPS,
spesifikasi, dan anggaran. 2. Provider PostgreSQL/object storage jika
tidak dikelola sendiri. 3. Sumber resmi batas administrasi, sungai,
drainase, dan kejadian banjir. 4. Ketersediaan data BMKG, BBWS, BPBD,
dan Pemko. 5. Periode historis yang akan dianalisis. 6. Kebijakan akses
publik dan internal. 7. Mekanisme otorisasi peringatan. 8. Kebutuhan
retensi dan backup. 9. Metode dan indikator validasi model.

------------------------------------------------------------------------

## 16. Referensi Teknis

-   Leafmap MapLibre: https://leafmap.org/maplibre/overview/
-   Leafmap Google Earth Engine:
    https://leafmap.org/maplibre/google_earth_engine/
-   Google Earth Engine Data Catalog:
    https://developers.google.com/earth-engine/datasets/catalog
-   Google Earth Engine Guides:
    https://developers.google.com/earth-engine/guides
-   MapLibre GL JS: https://maplibre.org/maplibre-gl-js/docs/
-   Next.js: https://nextjs.org/docs
-   FastAPI: https://fastapi.tiangolo.com/
-   PostGIS: https://postgis.net/documentation/
-   TiTiler: https://developmentseed.org/titiler/
-   Docker Compose: https://docs.docker.com/compose/
-   HEC-HMS: https://www.hec.usace.army.mil/software/hec-hms/
-   HEC-RAS: https://www.hec.usace.army.mil/software/hec-ras/
-   EPA SWMM:
    https://www.epa.gov/water-research/storm-water-management-model-swmm

------------------------------------------------------------------------

## 17. Catatan Penggunaan Dokumen

Dokumen ini adalah PRD baseline untuk memulai perancangan dan
development. Dokumen ini belum menggantikan: - Data inventory final yang
sudah diverifikasi. - Technical specification terperinci. - Physical
database schema dan migration. - Model specification dan validation
report. - SOP operasional dan SOP peringatan dini. - Security review dan
deployment runbook.

Setiap perubahan ruang lingkup, sumber data, metode analisis, atau
keputusan arsitektur perlu dicatat sebagai revisi dokumen agar
implementasi tetap konsisten.
