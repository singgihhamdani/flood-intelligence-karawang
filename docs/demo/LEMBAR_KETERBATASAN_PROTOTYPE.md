# Lembar Keterbatasan — Prototype Flood Intelligence Platform (Kabupaten Karawang)

> **STATUS: PROTOTYPE — DATA NON-RESMI (INTERNAL / NON-KOMERSIAL)**
> Dokumen ringkas 1 halaman (siap cetak A4) untuk pembaca non-teknis, internal, dan mitra instansi (BPBD, BBWS Citarum, PJT II, Pemkab Karawang).
> Versi metodologi: **`v0-prototype` (belum divalidasi formal)** · Cakupan pilot: **Kabupaten Karawang** (30 kecamatan, 309 desa/kelurahan) & **DAS Citarum**.

---

## 1. Apa Arti "Titik Rawan Genangan" di Aplikasi Ini?

- **Indikasi historis berbasis bukti satelit:** Poligon yang berulang kali menunjukkan sinyal anomali permukaan air pada arsip radar satelit **Sentinel-1 (periode 3 tahun, 2023–2026)** dibandingkan kondisi musiman normalnya (referensi 2017–2023).
- **Diperkuat konteks lahan & topografi:** Setiap titik dilengkapi jenis tutupan lahan (permukiman, sawah, tambak, campuran) dan indikator fisik (elevasi, kemiringan, posisi relatif terhadap sungai).
- **Alat bantu penyaringan awal:** Dirancang untuk membantu tim teknis dan analis **memprioritaskan peninjauan lapangan** serta mencatat verifikasi/penolakan secara transparan dan terekam (audit log).

## 2. Apa yang BUKAN Ditampilkan?

| Bukan Termasuk | Penjelasan Singkat |
|---|---|
| **Bukan peta resmi BPBD/BNPB** | Tidak menggantikan dokumen resmi kebencanaan, tata ruang (RTRW), atau dasar hukum publikasi publik. |
| **Bukan peringatan dini (early warning)** | Tidak memantau sensor waktu nyata dan tidak mengirim sirine/notifikasi evakuasi. |
| **Bukan prediksi / probabilitas banjir** | Angka frekuensi (mis. *"terdeteksi pada 12 dari 200 akuisisi"*) adalah **catatan sejarah deskriptif**, bukan peluang banjir di masa depan. |
| **Bukan kedalaman atau waktu tiba air** | Tidak menampilkan perkiraan tinggi genangan (cm/m) maupun *lead time* banjir (belum ada model hidraulika). |
| **Bukan data korban / sensus BPS** | Jumlah bangunan, penduduk, dan fasilitas di dalam poligon adalah **estimasi paparan** dari data publik, bukan korban terdampak aktual. |

## 3. Catatan Penting Saat Membaca Peta & Grafik

1. **Sawah & tambak dipisahkan secara default:** Karawang memiliki hamparan sawah irigasi dan tambak pesisir yang rutin tergenang air. Daftar utama hanya menampilkan area **permukiman & campuran** agar perhatian tidak tertimbun genangan pertanian normal (sawah tetap dapat dibuka lewat filter).
2. **Sinyal semu di kawasan padat/industri:** Pada area bangunan rapat, atap datar pabrik, atau bayangan gedung, radar satelit dapat keliru membaca pantulan seperti genangan. Aplikasi menampilkan **tanda peringatan (flag)** dan mewajibkan **tinjauan analis** sebelum sebuah titik berstatus *Terkonfirmasi*.
3. **Banjir sangat singkat dapat terlewat:** Satelit Sentinel-1 melintas secara berkala (sekitar tiap 6–12 hari), sehingga genangan yang surut dalam hitungan jam bisa tidak terekam.
4. **Hujan hulu dimoderasi waduk:** Curah hujan satelit **CHIRPS (±5,5 km)** adalah estimasi, bukan penakar hujan BMKG. Aliran dari hulu DAS Citarum (Bandung) diatur oleh **kaskade waduk Saguling–Cirata–Jatiluhur**, sehingga hujan lebat di hulu tidak berbanding lurus langsung dengan banjir hilir di Karawang.
5. **Tampilan 3D bersifat indikatif:** Bentuk permukaan memakai elevasi global **30 m** (kurang halus untuk tanggul/saluran kecil di dataran datar Karawang). Tinggi bangunan 3D memakai **nilai default 4–4,5 m** (bukan hasil pengukuran LiDAR atau survei tinggi gedung).

## 4. Ringkasan Sumber Data Prototype & Status

| Data | Sumber Publik | Label & Batasan Utama | Status di Prototype |
|---|---|---|---|
| Batas administrasi (`PD-01`) | HDX COD-AB Indonesia | Non-resmi (prototype); 30 kec., 309 desa | Terimpor (internal) |
| Batas DAS & sub-DAS (`PD-02`) | HydroBASINS L8 | Non-resmi (prototype); 10 sub-DAS | Terimpor (internal) |
| Elevasi / DEM & turunan (`PD-03/04`) | Copernicus GLO-30 (30 m) & MERIT Hydro HAND (±90 m) | Data publik; HAND berlisensi **non-komersial** | Terimpor (internal) |
| Curah hujan harian (`PD-05`) | CHIRPS V3 (UCSB CHC) | Estimasi satelit (±5,5 km, hari UTC) | Terimpor (126.000 baris) |
| Tutupan lahan & arsip S1 (`PD-06/07`) | WorldCover, Dynamic World, JRC GSW, Sentinel-1 | Hasil olahan `v0-prototype` (belum divalidasi) | Terimpor (internal) |
| Poligon titik rawan (`PD-08`) | Turunan arsip Sentinel-1 (`N5`) | 1.980 dalam Karawang (434 permukiman/campuran) | Terimpor (internal) |
| Sungai & fasilitas (`PD-09/10`) | OpenStreetMap (OSM) | Non-resmi; kelengkapan data bergantung kontributor | Terimpor (internal) |
| Bangunan & populasi (`PD-11/12`) | Google Open Buildings v3 & WorldPop 100 m | Estimasi ML / model (107.057 bgn; 189.572 sel) | Terimpor (internal) |
| Kejadian banjir historis (`PD-13`) | BNPB DIBI / laporan lapangan BPBD | Presisi dicatat jujur; belum ada arsip terimpor | Kosong (input manual tersedia) |

*Seluruh dataset non-resmi dikunci pada akses **internal** dan tidak dipublikasikan ke luar (kebijakan ADR-035).*

## 5. Yang Dibutuhkan untuk Naik ke Versi Resmi (MVP / v1)

Untuk memvalidasi metodologi menjadi `v1` dan mengganti data prototype, diperlukan dukungan data resmi dari instansi terkait: (1) **batas desa/RBI resmi BIG**, (2) **arsip laporan kejadian banjir bertitik/desa dari BPBD Karawang** untuk validasi lapangan, (3) **data penakar hujan BMKG**, (4) **data muka air, debit, dan operasi/pelepasan waduk BBWS Citarum & PJT II** (Saguling–Cirata–Jatiluhur), serta (5) **data demografi/fasilitas terverifikasi Pemkab Karawang**.
