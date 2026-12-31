/**
 * Generates a single self-contained, offline-ready interactive HTML portfolio
 * (`docs/portfolio/flood-intelligence-karawang-portfolio.html`) with embedded
 * base64 screenshots captured from the live Flood Intelligence Platform.
 *
 * Usage:
 *   node apps/web/scripts/build-portfolio-html.mjs
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "..", "..");
const SHOTS_DIR = path.join(REPO_ROOT, "docs", "portfolio", "_shots_tmp");
const OUT_FILE = path.join(
  REPO_ROOT,
  "docs",
  "portfolio",
  "flood-intelligence-karawang-portfolio.html",
);

// 1x1 light neutral SVG placeholder so #expImg never ships with an empty src="" before JS hydrates
const PLACEHOLDER_SVG =
  "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1440 860'%3E%3Crect width='1440' height='860' fill='%23f8fafc'/%3E%3C/svg%3E";

function loadShots() {
  const keys = [
    ["overview", "01-overview.jpg"],
    ["scenarios", "02-scenarios.jpg"],
    ["map", "03-map.jpg"],
    ["rainfall", "04-rainfall.jpg"],
    ["ranking", "05-hotspots-ranking.jpg"],
    ["catalog", "06-data-catalog.jpg"],
  ];

  if (fs.existsSync(path.join(SHOTS_DIR, "01-overview.jpg"))) {
    const out = {};
    for (const [k, filename] of keys) {
      const b64 = fs.readFileSync(path.join(SHOTS_DIR, filename)).toString("base64");
      out[k] = `data:image/jpeg;base64,${b64}`;
    }
    return out;
  }

  // Fallback: reuse already-embedded base64 images from existing standalone HTML
  if (fs.existsSync(OUT_FILE)) {
    const existing = fs.readFileSync(OUT_FILE, "utf-8");
    const m =
      existing.match(/const SHOTS = Object\.assign\(\s*\{[\s\S]*?\},\s*(\{[\s\S]*?\})\s*\);/) ||
      existing.match(/const SHOTS = (\{[\s\S]*?\});/);
    if (m) {
      const parsed = JSON.parse(m[1]);
      if (!parsed.scenarios) {
        const heroMatch = existing.match(/id="heroImg"[\s\S]*?src="(data:image\/jpeg;base64,[^"]+)"/);
        if (heroMatch) parsed.scenarios = heroMatch[1];
      }
      if (parsed.overview && parsed.scenarios && parsed.map && parsed.rainfall && parsed.ranking && parsed.catalog) {
        return parsed;
      }
    }
  }
  throw new Error("Screenshots tidak ditemukan. Jalankan capture-portfolio-shots.mjs terlebih dahulu.");
}

function main() {
  const shots = loadShots();
  // Store scenarios directly in #heroImg (R-40) and keep only the other 5 in SHOTS JS dict so base64 is never duplicated
  const jsShots = {
    overview: shots.overview,
    map: shots.map,
    rainfall: shots.rainfall,
    ranking: shots.ranking,
    catalog: shots.catalog,
  };

  const modulesData = [
    {
      id: "scenarios",
      shotKey: "scenarios",
      tab: "Simulasi 2D/3D",
      category: "Hidrodinamika 2D · Deltares SFINCS",
      title: "Simulasi aliran banjir 96 jam dengan kedalaman dan kecepatan per titik",
      caption: "Halaman /scenarios menampilkan simulasi hujan lebat dan pasang 23 sampai 27 Feb 2023 pada grid 100 m.",
      alt: "Tampilan halaman Simulasi Hidrodinamika 2D/3D Deltares SFINCS berbasis DEMNAS Resmi BIG 8 m dan SCS Curve Number dengan komparasi dampak alih fungsi lahan RTRW 2025 pada Kabupaten Karawang",
      summary:
        "Menjalankan model fisika perairan dangkal 2D sungguhan di atas DEMNAS Resmi BIG 8 m dengan infiltrasi SCS Curve Number (tanah OpenLandMap USDA HSG C-D) pada 235.861 sel aktif untuk membandingkan kondisi eksisting vs skenario alih fungsi kawasan terbangun RTRW 2025.",
      highlights: [
        "Konversi 40.474 ha zona terbangun RTRW 2025 menurunkan retensi tanah 65,6% (CN 80,95 menjadi 92,49) dan menambah genangan dalam >0,50 m sebesar +976 ha (+4,95%) di 65 desa, terbesar di Wanasari (+157 ha), Kalihurip (+129 ha), dan Tegallega (+123 ha).",
        "Panel validasi spasial eksploratif mencatat CSI 50,1% (POD 100%, FAR 49,9%) terhadap arsip Sentinel-1 10 m dan mencakup 33/33 titik GPS survei BPBD.",
        "Banner status non-operasional tampil otomatis di atas peta sampai data debit resmi BBWS Citarum dan profil tanggul masuk.",
      ],
      techNote:
        "Dijalankan dengan Deltares SFINCS v2.5.0 via Docker (dt rata-rata 5,844 detik, nol NaN) menggunakan infiltrasi SCS-CN Method B (smaxfile, sefffile, ksfile) dan ekstraksi thalweg 8 m. Keluaran NetCDF dikonversi menjadi 19 raster Float32 COG per skenario dengan kontrak engine-agnostic siap impor HEC-RAS 2D.",
    },
    {
      id: "map",
      shotKey: "map",
      tab: "Map Explorer",
      category: "Kartografi Interaktif · 2D & 3D",
      title: "Peta terpadu 309 desa, 6.004 km sungai, dan histori banjir BPBD",
      caption: "Halaman /map menggabungkan batas resmi Pemda, sungai BIG, titik rawan Sentinel-1, dan 1.968 fasilitas.",
      alt: "Tampilan Map Explorer menampilkan batas 309 desa Kabupaten Karawang, jaringan sungai 6.004 km, titik rawan genangan Sentinel-1 10 meter, dan histori banjir BPBD",
      summary:
        "Ruang kerja peta utama untuk menyalakan layer secara selektif, menyaring fasilitas berdasarkan status verifikasi, mencari desa lewat pintasan Ctrl+K, memantau Sempadan Sungai RTRW 2025 (K09B), dan memutar histori banjir dari waktu ke waktu di atas terrain 3D DEMNAS Resmi BIG 8 m.",
      highlights: [
        "Menyatukan batas 309 desa resmi (D-01), seluruh 5.674 segmen (6.004,34 km) jaringan sungai dan irigasi utuh (D-09), 1.296 poligon Sempadan Sungai RTRW (7.202 ha), 2.721 poligon Sentinel-1, dan 301 arsip BPBD.",
        "Sorotan fitur aktif mengikuti objek yang dipilih dari tabel atau pencarian sehingga konteks lokasi tidak pernah hilang.",
        "Memisahkan batas administratif Karawang dari cakupan hidrologis DAS Citarum hulu hingga hilir.",
      ],
      techNote:
        "Dibangun dengan MapLibre GL JS tanpa kunci API peta berbayar. Seluruh raster dilayani oleh TiTiler berbasis allowlist UUID PostGIS untuk mencegah SSRF, dengan urutan layer (Raster, Poligon, Garis, Titik) dan prioritas klik yang dikunci deterministik.",
    },
    {
      id: "rainfall",
      shotKey: "rainfall",
      tab: "Cuaca & Hujan",
      category: "BMKG Live & Arsip 10 Tahun",
      title: "Prakiraan cuaca 7 hari hulu hingga hilir dan arsip hujan 3.621 hari",
      caption: "Halaman /rainfall menyandingkan prakiraan BMKG + Open-Meteo di 5 titik DAS dengan arsip CHIRPS 2017 sampai 2026.",
      alt: "Halaman Curah Hujan menampilkan panel prakiraan cuaca 7 hari real-time BMKG dan Open-Meteo untuk 5 titik pantau hulu hingga hilir Citarum beserta arsip CHIRPS 2017 sampai 2026",
      summary:
        "Memantau prakiraan cuaca terkini di 5 lokasi strategis (Karawang Kota, Karangligar, Pesisir Cibuaya, Waduk Jatiluhur, dan Hulu Bandung) sekaligus menyediakan arsip hujan harian 10 tahun untuk konteks musiman.",
      highlights: [
        "Grafik interaktif per jam WIB untuk presipitasi, suhu, dan kecepatan angin lengkap dengan 7 kartu harian yang dapat diklik.",
        "Preset arsip CHIRPS menjangkau 30 hari hingga Arsip Penuh 2017+ (3.621 hari, 434.520 baris) dengan akumulasi 3, 7, dan 30 hari.",
        "Menyertakan catatan moderasi waduk agar hujan di hulu tidak disalahartikan sebagai prediksi banjir otomatis di hilir.",
      ],
      techNote:
        "Proxy FastAPI mengambil API Publik Resmi BMKG (dengan follow_redirects untuk HTTP 301) dan Open-Meteo secara paralel, disimpan pada cache memori 15 menit dengan fallback parsial bila salah satu sumber sedang timeout.",
    },
    {
      id: "ranking",
      shotKey: "ranking",
      tab: "Peringkat Desa",
      category: "Fusi Bukti Satelit & BPBD",
      title: "Prioritas 195 desa yang menampilkan titik buta permukiman padat",
      caption: "Halaman /hotspots menyandingkan deteksi satelit Sentinel-1 (E1) dan laporan resmi BPBD (E2) secara terpisah.",
      alt: "Tabel Peringkat Desa Kabupaten Karawang yang menggabungkan titik rawan satelit Sentinel-1 E1 dan laporan historis BPBD E2 termasuk desa blind spot permukiman padat",
      summary:
        "Radar satelit sering melewatkan banjir di perumahan padat karena pantulan ganda dinding bangunan. Dengan memadukan laporan resmi BPBD di samping deteksi satelit, 57 desa permukiman yang sebelumnya tersembunyi kini tampil jelas.",
      highlights: [
        "Menampilkan 195 desa Karawang dengan filter bukti E1+E2 Terkonfirmasi, Laporan BPBD Saja, atau Indikasi Satelit Saja.",
        "Memisahkan 91.456 ha sawah irigasi KP2B dan mengecualikan 8.217 ha tambak pesisir agar tidak menggeser prioritas permukiman.",
        "Setiap kolom menampilkan angka asli dari sumber datanya tanpa menyembunyikan hasil di balik skor indeks komposit.",
      ],
      techNote:
        "Query SQL menggabungkan poligon Sentinel-1 (E1) dan arsip kejadian terverifikasi BPBD (E2) lewat FULL OUTER JOIN dan agregasi paparan ST_Union di PostGIS agar bangunan tidak terhitung ganda.",
    },
    {
      id: "overview",
      shotKey: "overview",
      tab: "Ringkasan",
      category: "Dashboard Eksekutif",
      title: "Situasi wilayah, antrean tinjauan, dan cuaca 24 jam dalam satu layar",
      caption: "Halaman /overview menyajikan 5 indikator langsung dari PostGIS dan perbandingan cuaca Hilir vs Hulu Citarum.",
      alt: "Dashboard Ringkasan Kabupaten Karawang menampilkan 5 kartu indikator utama, kartu perbandingan cuaca 24 jam Hilir Karawang vs Hulu Bandung, dan 5 desa teratas",
      summary:
        "Dirancang agar pimpinan daerah atau tim teknis menangkap kondisi Karawang dalam hitungan detik: lokasi terkonfirmasi, estimasi bangunan terpapar, curah hujan 7 hari, arsip BPBD, cuaca 24 jam Hilir vs Hulu, dan kesehatan sistem.",
      highlights: [
        "Setiap angka indikator membawa label asal data (Dilaporkan, Estimasi Satelit, atau Olahan) beserta tahun pembaruannya.",
        "Kartu cuaca 24 jam membandingkan langsung Karawang Kota (Hilir) dengan Kertasari, Bandung (Hulu Citarum).",
        "Daftar 5 desa teratas dapat diklik untuk langsung membuka fokus lokasi pada peta 3D.",
      ],
      techNote:
        "Seluruh kartu indikator ditarik langsung dari endpoint FastAPI + PostGIS (bukan angka statis) dan disertai panel kesiapan layanan yang memantau database, TiTiler, serta kelengkapan 16/16 dataset aktif.",
    },
    {
      id: "catalog",
      shotKey: "catalog",
      tab: "Katalog Data",
      category: "Tata Kelola & Jejak Audit",
      title: "Inventaris transparan 16 dataset aktif lengkap dengan lisensi dan QA",
      caption: "Halaman /data mencatat penyedia, CRS, resolusi, lisensi, dan batasan ilmiah setiap dataset.",
      alt: "Halaman Katalog Data menampilkan 16 dataset terimpor lengkap dengan status QA, asal data, lisensi, dan batasan penggunaan ilmiah",
      summary:
        "Memudahkan instansi pemerintah memeriksa asal-usul setiap layer sebelum digunakan dalam rapat perencanaan, termasuk verifikasi DEMNAS Resmi BIG 8 m, Tanah USDA SCS-CN, Sempadan K09B, dan 2 skenario SFINCS 2D.",
      highlights: [
        "Menampilkan penyedia, sistem koordinat, resolusi spasial, rentang waktu, dan status uji kualitas untuk seluruh 16 dataset aktif.",
        "Mencatat penutupan sunset gate ADR-037 secara terbuka: 10/10 lembar DEMNAS Resmi BIG 8 m + HAND Internal, Tanah USDA SCS-CN, serta Sempadan Sungai RTRW 2025 (K09B) sudah aktif.",
        "Terhubung dengan kontrol peran (Admin, Analyst, Operator, Viewer) dan pencatatan jejak audit verifikasi.",
      ],
      techNote:
        "Pipeline impor CLI memverifikasi checksum SHA-256, validitas geometri, dan struktur COG secara otomatis. Versioning non-destruktif melindungi catatan manual_override operator saat data resmi diperbarui.",
    },
  ];

  const pipelineStages = [
    {
      step: "01",
      title: "Akuisisi Data Resmi & Satelit",
      short: "Pemda Karawang, BPBD, BIG, Sentinel-1, CHIRPS, BMKG",
      detail:
        "Data resmi instansi (batas 309 desa D-01, 10/10 lembar DEMNAS Resmi BIG 8 m + HAND Internal D-03, jaringan sungai 5.674 segmen D-09, Sempadan Sungai K09B, 301 kejadian banjir BPBD D-10, dan zonasi sawah/tambak RTRW 2025) dipisahkan secara jelas dari data satelit dan cuaca publik (1.123 scene Sentinel-1 2017 sampai 2025, 3.621 hari CHIRPS V3, BMKG, dan Open-Meteo).",
      specs: [
        "CRS analisis metrik: EPSG:32748 (UTM Zone 48S)",
        "CRS penyimpanan web: EPSG:4326 (WGS84), datum EGM2008",
        "Preservasi manual_override saat re-import data resmi",
      ],
    },
    {
      step: "02",
      title: "Kalibrasi SAR 10 m & Solver 2D",
      short: "Google Earth Engine, Python/Rasterio, Deltares SFINCS",
      detail:
        "Arsip radar Sentinel-1 9 tahun diproses untuk memisahkan anomali genangan dari sawah irigasi dan tambak, lalu dikalibrasi terhadap 33 titik survei GPS BPBD. Secara paralel, Deltares SFINCS v2.5.0 mensimulasikan aliran banjir 2D berbasis DEMNAS BIG 8 m pada 235.861 sel aktif (grid 100 m) selama 96 jam kejadian Februari 2023.",
      specs: [
        "Recall SAR naik dari 21,2% ke 33,3%; F1 naik dari 20,1% ke 36,7%",
        "Ukuran GeoJSON hotspot turun dari 71,9 MB menjadi 15,15 MB",
        "SFINCS v2.5.0 stabil penuh (dt 5,854 dtk) menghasilkan 19 Float32 COG",
      ],
    },
    {
      step: "03",
      title: "Basis Data Spasial & Tile Terkontrol",
      short: "PostgreSQL 17 + PostGIS 3.5, FastAPI, TiTiler",
      detail:
        "Seluruh vektor, arsip kejadian, paparan bangunan, dan metadata simulasi dikelola pada PostgreSQL/PostGIS dengan 5 migrasi Alembic. FastAPI menyediakan REST API bertipe ketat dan CLI impor idempoten, sementara TiTiler hanya menyajikan UUID aset yang terdaftar di database.",
      specs: [
        "3 container Docker ringan (db, api, tiler) dengan batas RAM terkendali",
        "Endpoint /scenarios/{slug}/point membaca Float32 langsung dari COG",
        "104 tes backend (pytest), ruff bersih, dan mypy strict 0 error",
      ],
    },
    {
      step: "04",
      title: "Aplikasi Web Interaktif 2D/3D",
      short: "Next.js 16, React, TypeScript, MapLibre GL JS",
      detail:
        "Antarmuka web menyajikan peta 2D/3D, playback simulasi hidrodinamika, grafik cuaca 7 hari BMKG + Open-Meteo, arsip hujan 10 tahun, tabel peringkat desa E1+E2, serta alur verifikasi fasilitas dan kejadian dengan audit log.",
      specs: [
        "17 route Next.js terkompilasi bersih (tsc 0 error, 43 tes Vitest lulus)",
        "Responsif untuk layar analisis desktop dan perangkat ponsel 390 px",
        "Reverse-proxy satu origin dengan proteksi CSRF dan pemisahan label resmi",
      ],
    },
  ];

  const governanceRows = [
    {
      name: "Batas Kabupaten, Kecamatan & 309 Desa (D-01)",
      source: "Pemkab Karawang (Peta Dasar RTRW, Ajudikasi)",
      status: "official",
      statusLabel: "Resmi Pemda",
      note: "Aktif di PostGIS. Dipakai untuk agregasi desa, peringkat, dan dampak simulasi.",
    },
    {
      name: "Jaringan Sungai, Irigasi & Drainase (D-09, D-22)",
      source: "BIG RBI 1:25.000 + DPUPR RTRW 2025",
      status: "official",
      statusLabel: "Resmi BIG & Pemda",
      note: "5.674 segmen (6.004,34 km) untuk kontinuitas alur sungai SFINCS dan konteks peta.",
    },
    {
      name: "Arsip Kejadian Banjir Historis (D-10)",
      source: "BPBD Kabupaten Karawang",
      status: "official",
      statusLabel: "Resmi BPBD",
      note: "301 kejadian (33 titik GPS presisi tinggi + 268 rekap desa 2023 sampai 2025).",
    },
    {
      name: "Konteks Lahan Sawah KP2B & Tambak (D-14, D-15)",
      source: "Basis Data RTRW Kab. Karawang 2025 (1:50.000)",
      status: "official",
      statusLabel: "Resmi Pemda",
      note: "91.456 ha sawah pangan dan 8.217 ha tambak pesisir untuk menyaring positif palsu.",
    },
    {
      name: "Prakiraan Cuaca 3-Jaman Real-Time",
      source: "API Publik Resmi BMKG + Open-Meteo 7 Hari",
      status: "official",
      statusLabel: "Resmi BMKG + Publik",
      note: "5 titik pantau hulu hingga hilir aktif live. Berlabel prakiraan cuaca, bukan prediksi banjir.",
    },
    {
      name: "Curah Hujan Harian 2017 sampai 2026 (D-04)",
      source: "UCSB CHIRPS V3 Daily SAT (~5,5 km)",
      status: "official",
      statusLabel: "Satelit Operasional",
      note: "3.621 hari (434.520 baris). Belum dikalibrasi terhadap pos penakar hujan BMKG/BBWS.",
    },
    {
      name: "Titik Rawan Genangan Sentinel-1 10 m (D-06, D-08)",
      source: "ESA Copernicus Sentinel-1 Dual-Pol (1.123 scene)",
      status: "prototype",
      statusLabel: "Kandidat Terkalibrasi",
      note: "2.721 poligon (10.502,6 ha), 11 terkonfirmasi E1+E2 BPBD. Menunggu validasi lapangan penuh.",
    },
    {
      name: "Elevasi DEM 3D & HAND Internal (D-03)",
      source: "DEMNAS Resmi BIG v1.0 Float32 (8 m, 10/10 NLP) + HAND Internal D-09",
      status: "official",
      statusLabel: "Resmi BIG · Lolos Gate",
      note: "100% cakupan Karawang (EGM2008). Menutup sunset gate lisensi non-komersial ADR-037 sepenuhnya.",
    },
    {
      name: "Fasilitas Penting & Jejak Bangunan (D-16, D-18)",
      source: "Hibrida: 65 Resmi Pemda/BPBD + 1.903 OSM + Open Buildings v3",
      status: "prototype",
      statusLabel: "Parsial / Estimasi",
      note: "Status verifikasi ditampilkan per titik; 1.903 titik OSM menunggu verifikasi Dinkes/Disdik.",
    },
    {
      name: "Simulasi Hidrodinamika 2D/3D (FR-17 Tingkat C)",
      source: "Deltares SFINCS v2.5.0 (Pilot Karawang 100 m)",
      status: "prototype",
      statusLabel: "Non-Operasional",
      note: "Menunggu seri debit/TMA BBWS Citarum (D-11/D-20), profil tanggul (D-21), dan pasang surut BIG (D-25).",
    },
  ];

  const html = `<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Portofolio Studi Kasus: Flood Intelligence Platform Kabupaten Karawang | Singgih Hamdani</title>
  <link rel="icon" type="image/svg+xml" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%231d4ed8'/%3E%3Cpath d='M16 6c-4 5.5-7 9.2-7 13a7 7 0 0 0 14 0c0-3.8-3-7.5-7-13z' fill='%23ffffff'/%3E%3C/svg%3E" />
  <meta name="description" content="Portofolio interaktif pengembangan Flood Intelligence Platform Kabupaten Karawang: fusi Sentinel-1 10 m, BPBD, simulasi hidrodinamika 2D Deltares SFINCS, dan prakiraan cuaca BMKG real-time." />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root {
      --bg: #ffffff;
      --surface-subtle: #f8fafc;
      --surface-tint: #f1f5f9;
      --ink: #0f172a;
      --ink-2: #334155;
      --muted: #475569;
      --hairline: #e2e8f0;
      --frame-border: #cbd5e1;
      --control-border: #718096;
      --accent: #1d4ed8;
      --accent-dark: #1e40af;
      --accent-soft: #eff6ff;
      --emerald-bg: #ecfdf5;
      --emerald-ink: #065f46;
      --amber-bg: #fffbeb;
      --amber-ink: #92400e;
      --radius: 10px;
      --shadow-shot: 0 16px 38px -22px rgba(15, 23, 42, 0.2), 0 2px 6px rgba(15, 23, 42, 0.05);
    }

    *, *::before, *::after { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 0.96rem;
      line-height: 1.65;
      -webkit-font-smoothing: antialiased;
      font-variant-numeric: tabular-nums;
    }

    .skip-link {
      position: absolute;
      left: -9999px;
      top: 8px;
      z-index: 300;
      background: var(--accent);
      color: #ffffff;
      padding: 10px 16px;
      border-radius: 6px;
      font-size: 0.85rem;
      font-weight: 700;
    }
    .skip-link:focus {
      left: 12px;
      text-decoration: none;
    }

    a { color: var(--accent); text-decoration: none; }
    a:hover { text-decoration: underline; }
    button, a[href], summary, [role="tab"] { cursor: pointer; }
    button:disabled { cursor: not-allowed; opacity: 0.55; }
    :focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }

    /* Reading progress bar */
    .progress-track {
      position: fixed;
      top: 0;
      left: 0;
      width: 100%;
      height: 2px;
      background: transparent;
      z-index: 120;
      pointer-events: none;
    }
    .progress-fill {
      height: 100%;
      width: 0%;
      background: var(--accent);
      transition: width 80ms linear;
    }

    /* Clean Solid Sticky Navigation (zero blur) */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 80;
      background: var(--bg);
      border-bottom: 1px solid var(--hairline);
    }
    .topbar-inner {
      max-width: 1180px;
      margin: 0 auto;
      padding: 12px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
    }
    .brand {
      display: inline-flex;
      align-items: center;
      color: var(--ink);
      font-weight: 700;
      font-size: 14.5px;
      letter-spacing: -0.015em;
    }
    .brand:hover { text-decoration: none; }
    .nav-links {
      display: flex;
      align-items: center;
      gap: 22px;
      font-size: 13.5px;
      font-weight: 500;
    }
    .nav-links a {
      color: var(--muted);
      padding: 6px 0;
      border-bottom: 2px solid transparent;
      transition: color 140ms ease, border-color 140ms ease;
    }
    .nav-links a:hover {
      color: var(--ink);
      text-decoration: none;
    }
    .nav-links a[aria-current="location"] {
      color: var(--accent);
      font-weight: 600;
      border-bottom-color: var(--accent);
    }
    .topbar-actions {
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .btn.mobile-menu-btn {
      display: none;
    }
    .mobile-nav {
      display: none;
      border-top: 1px solid var(--hairline);
      background: var(--bg);
      padding: 10px 16px 14px;
    }
    .mobile-nav.open {
      display: block;
    }
    .mobile-nav-list {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .mobile-nav a {
      display: flex;
      align-items: center;
      min-height: 44px;
      padding: 0 12px;
      border-radius: 8px;
      font-size: 14px;
      font-weight: 600;
      color: var(--ink-2);
    }
    .mobile-nav a:hover {
      background: var(--surface-tint);
      color: var(--ink);
      text-decoration: none;
    }
    .mobile-nav a[aria-current="location"] {
      background: var(--accent-soft);
      color: var(--accent);
    }

    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      min-height: 40px;
      padding: 0 16px;
      border-radius: 8px;
      font-family: inherit;
      font-size: 13.5px;
      font-weight: 600;
      border: 1px solid transparent;
      transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease;
      white-space: nowrap;
    }
    .btn-primary {
      background: var(--accent);
      color: #ffffff;
    }
    .btn-primary:hover { background: var(--accent-dark); text-decoration: none; }
    .btn-primary:active { background: #1e3a8a; }
    .btn-outline {
      background: var(--bg);
      color: var(--ink);
      border-color: var(--control-border);
    }
    .btn-outline:hover { background: var(--surface-tint); text-decoration: none; }
    .btn-outline:active { background: #e2e8f0; }

    .container {
      max-width: 1180px;
      margin: 0 auto;
      padding: 0 24px;
    }

    /* Hero */
    .hero {
      padding: 64px 0 48px;
      background: var(--bg);
    }
    .hero-grid {
      display: grid;
      grid-template-columns: minmax(0, 0.96fr) minmax(0, 1.24fr);
      gap: 48px;
      align-items: center;
    }
    .meta-line {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 4px 16px;
      font-size: 13px;
      color: var(--muted);
      margin-bottom: 16px;
    }
    .meta-line strong { color: var(--ink); font-weight: 700; }
    .hero h1 {
      margin: 0 0 18px;
      font-size: clamp(28px, 3.8vw, 44px);
      line-height: 1.14;
      letter-spacing: -0.03em;
      font-weight: 800;
      color: var(--ink);
    }
    .hero h1 .accent-phrase {
      color: var(--accent);
    }
    .hero-lead {
      margin: 0 0 26px;
      font-size: clamp(15px, 1.4vw, 16.5px);
      color: var(--ink-2);
      line-height: 1.72;
    }
    .hero-cta {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 18px;
    }
    .hero-note {
      margin: 0;
      font-size: 12.5px;
      color: var(--muted);
    }

    /* Clean Borderless-Chrome Screenshot Figure */
    .shot-figure {
      margin: 0;
    }
    .shot-img-btn {
      display: block;
      width: 100%;
      padding: 0;
      border: 1px solid var(--frame-border);
      border-radius: 12px;
      overflow: hidden;
      background: var(--bg);
      box-shadow: var(--shadow-shot);
      transition: border-color 140ms ease, transform 140ms ease;
    }
    .shot-img-btn:hover {
      border-color: var(--accent);
    }
    .shot-img-btn:active {
      transform: scale(0.996);
    }
    .shot-img-btn img {
      display: block;
      width: 100%;
      height: auto;
      aspect-ratio: 1440 / 860;
      object-fit: cover;
    }
    .shot-caption {
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      gap: 12px;
      margin-top: 10px;
      font-size: 12.5px;
      color: var(--muted);
    }
    .shot-zoom-hint {
      flex-shrink: 0;
      font-weight: 600;
      color: var(--accent);
    }

    /* Open Editorial Metrics Strip (zero box walls) */
    .metrics-strip {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 28px;
      margin-top: 48px;
      padding: 26px 0;
      border-top: 1px solid var(--hairline);
      border-bottom: 1px solid var(--hairline);
    }
    .metric-val {
      font-size: clamp(22px, 2.4vw, 28px);
      font-weight: 800;
      letter-spacing: -0.025em;
      color: var(--ink);
      line-height: 1.15;
    }
    .metric-lbl {
      margin-top: 6px;
      font-size: 13px;
      font-weight: 600;
      color: var(--ink-2);
    }
    .metric-src {
      margin-top: 3px;
      font-size: 12px;
      color: var(--muted);
    }

    /* Varied Section Rhythm (RHYTHM 2) */
    section[id] {
      scroll-margin-top: 76px;
    }
    section.band {
      padding: 72px 0;
    }
    section.band-subtle {
      background: var(--surface-subtle);
    }
    section.band-feature {
      padding: 88px 0;
      background: var(--bg);
    }
    section.band-compact {
      padding: 64px 0;
    }
    .section-head {
      max-width: 720px;
      margin-bottom: 36px;
    }
    .section-index {
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 12px;
      font-weight: 600;
      color: var(--accent);
      margin-bottom: 8px;
    }
    .section-head h2 {
      margin: 0 0 12px;
      font-size: clamp(23px, 2.8vw, 32px);
      line-height: 1.2;
      letter-spacing: -0.025em;
      font-weight: 800;
    }
    .section-head p {
      margin: 0;
      color: var(--ink-2);
      font-size: 15.5px;
      line-height: 1.7;
    }

    /* Section 1: Problem & Approach (Clean Open Split) */
    .problem-layout {
      display: grid;
      grid-template-columns: minmax(0, 1.12fr) minmax(0, 0.88fr);
      gap: 48px;
      align-items: start;
    }
    .prose p {
      margin: 0 0 16px;
      color: var(--ink-2);
    }
    .prose h3 {
      margin: 26px 0 8px;
      font-size: 16.5px;
      font-weight: 700;
      color: var(--ink);
    }
    .prose h3:first-child { margin-top: 0; }
    .approach-col h3 {
      margin: 0 0 14px;
      font-size: 14px;
      font-weight: 700;
      color: var(--ink);
    }
    .fact-list {
      list-style: none;
      margin: 0;
      padding: 0;
      border-top: 1px solid var(--hairline);
    }
    .fact-list li {
      padding: 14px 0;
      border-bottom: 1px solid var(--hairline);
      font-size: 13.5px;
      color: var(--ink-2);
    }
    .fact-title {
      display: block;
      font-weight: 700;
      color: var(--ink);
      margin-bottom: 3px;
    }

    /* Section 2: Interactive 6-Module Product Explorer (Clean Underline Tabs) */
    .explorer-tabs {
      display: flex;
      flex-wrap: wrap;
      gap: 4px 20px;
      border-bottom: 1px solid var(--hairline);
      margin-bottom: 32px;
    }
    .explorer-tab {
      min-height: 44px;
      padding: 10px 2px;
      border: 0;
      border-bottom: 2px solid transparent;
      margin-bottom: -1px;
      background: transparent;
      color: var(--muted);
      font-family: inherit;
      font-size: 14px;
      font-weight: 600;
      transition: color 140ms ease, border-color 140ms ease;
    }
    .explorer-tab:hover {
      color: var(--ink);
    }
    .explorer-tab[aria-selected="true"] {
      color: var(--accent);
      border-bottom-color: var(--accent);
    }
    .explorer-body {
      display: grid;
      grid-template-columns: minmax(0, 1.38fr) minmax(0, 0.82fr);
      gap: 36px;
      align-items: start;
    }
    .explorer-copy {
      padding-top: 4px;
    }
    .module-kicker {
      display: block;
      font-size: 12.5px;
      font-weight: 600;
      color: var(--accent);
      margin-bottom: 8px;
    }
    .explorer-copy h3 {
      margin: 0 0 12px;
      font-size: clamp(19px, 2vw, 22px);
      line-height: 1.3;
      letter-spacing: -0.02em;
    }
    .explorer-copy > p {
      margin: 0 0 16px;
      font-size: 14.5px;
      color: var(--ink-2);
      line-height: 1.7;
    }
    .highlight-list {
      margin: 0;
      padding-left: 18px;
      font-size: 14px;
      color: var(--ink-2);
    }
    .highlight-list li {
      margin-bottom: 9px;
    }
    .tech-details {
      margin-top: 18px;
      padding-top: 14px;
      border-top: 1px solid var(--hairline);
      font-size: 13.5px;
      color: var(--ink-2);
    }
    .tech-details summary {
      font-weight: 600;
      color: var(--ink);
      list-style: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      min-height: 36px;
    }
    .tech-details summary::-webkit-details-marker { display: none; }
    .tech-details summary::before {
      content: "+";
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-weight: 600;
      color: var(--accent);
      width: 14px;
    }
    .tech-details[open] summary::before {
      content: "-";
    }
    .tech-details p {
      margin: 8px 0 0;
      font-size: 13px;
      color: var(--muted);
      line-height: 1.65;
    }

    /* Print-only gallery showing all 6 modules when printed to PDF */
    .print-gallery { display: none; }

    /* Section 3: Interactive 4-Stage Pipeline Explorer (Open Top-Rule Steps, no nested boxes) */
    .pipeline-steps {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 16px;
      margin-bottom: 28px;
    }
    .pipe-btn {
      text-align: left;
      padding: 16px 14px;
      border: 0;
      border-top: 3px solid var(--frame-border);
      border-radius: 0 0 8px 8px;
      background: transparent;
      font-family: inherit;
      transition: background-color 140ms ease, border-color 140ms ease;
    }
    .pipe-btn:hover {
      background: var(--surface-tint);
      border-top-color: var(--control-border);
    }
    .pipe-btn[aria-selected="true"] {
      background: var(--bg);
      border-top-color: var(--accent);
    }
    .pipe-num {
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 11.5px;
      font-weight: 600;
      color: var(--accent);
    }
    .pipe-title {
      display: block;
      margin-top: 5px;
      font-size: 14.5px;
      font-weight: 700;
      color: var(--ink);
      line-height: 1.3;
    }
    .pipe-short {
      display: block;
      margin-top: 5px;
      font-size: 12.5px;
      color: var(--muted);
      line-height: 1.45;
    }
    .pipeline-detail {
      background: var(--bg);
      border-radius: var(--radius);
      padding: 28px;
      display: grid;
      grid-template-columns: minmax(0, 1.3fr) minmax(0, 0.9fr);
      gap: 36px;
      align-items: start;
    }
    .pipeline-detail h3 {
      margin: 0 0 10px;
      font-size: 18px;
    }
    .pipeline-detail p {
      margin: 0;
      font-size: 14.5px;
      color: var(--ink-2);
      line-height: 1.7;
    }
    .spec-col {
      border-left: 1px solid var(--hairline);
      padding-left: 24px;
    }
    .spec-col h4 {
      margin: 0 0 10px;
      font-size: 13px;
      font-weight: 700;
      color: var(--ink);
    }
    .spec-col ul {
      margin: 0;
      padding-left: 18px;
      font-size: 13.5px;
      color: var(--ink-2);
    }
    .spec-col li { margin-bottom: 8px; }

    /* Section 4: Engineering Challenges Solved (Clean Open Editorial Rows) */
    .challenge-list {
      border-top: 1px solid var(--hairline);
    }
    .challenge-row {
      display: grid;
      grid-template-columns: 260px minmax(0, 1fr) 235px;
      gap: 28px;
      padding: 26px 0;
      border-bottom: 1px solid var(--hairline);
      align-items: start;
    }
    .challenge-row h3 {
      margin: 0;
      font-size: 15.5px;
      font-weight: 700;
      color: var(--ink);
      line-height: 1.4;
    }
    .challenge-row p {
      margin: 0;
      font-size: 14.5px;
      color: var(--ink-2);
      line-height: 1.68;
    }
    .challenge-outcome {
      font-family: "JetBrains Mono", ui-monospace, monospace;
      font-size: 12px;
      color: var(--ink);
      line-height: 1.75;
    }

    /* Section 5: Scientific Honesty & Governance Table */
    .filter-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 18px;
    }
    .filter-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .filter-pill {
      min-height: 40px;
      padding: 6px 14px;
      border-radius: 8px;
      border: 1px solid var(--control-border);
      background: var(--bg);
      color: var(--ink);
      font-family: inherit;
      font-size: 13px;
      font-weight: 600;
      transition: background-color 140ms ease, border-color 140ms ease, color 140ms ease;
    }
    .filter-pill:hover { background: var(--surface-tint); }
    .filter-pill[aria-pressed="true"] {
      background: var(--ink);
      border-color: var(--ink);
      color: #ffffff;
    }
    .gov-live {
      font-size: 12.5px;
      color: var(--muted);
    }
    .table-wrap {
      background: var(--bg);
      border-radius: var(--radius);
      overflow-x: auto;
    }
    table.gov-table {
      width: 100%;
      border-collapse: collapse;
      text-align: left;
      font-size: 13.5px;
    }
    table.gov-table th {
      color: var(--muted);
      font-size: 12px;
      font-weight: 700;
      padding: 14px 16px;
      border-bottom: 1px solid var(--hairline);
    }
    table.gov-table td {
      padding: 14px 16px;
      border-bottom: 1px solid var(--hairline);
      vertical-align: top;
      color: var(--ink-2);
    }
    table.gov-table tr:last-child td { border-bottom: 0; }
    table.gov-table td:first-child { font-weight: 600; color: var(--ink); }
    .status-badge {
      display: inline-block;
      font-size: 12px;
      font-weight: 600;
      padding: 4px 9px;
      border-radius: 6px;
      white-space: nowrap;
    }
    .status-official {
      background: var(--emerald-bg);
      color: var(--emerald-ink);
    }
    .status-prototype {
      background: var(--amber-bg);
      color: var(--amber-ink);
    }

    /* Footer */
    footer.site-footer {
      padding: 52px 0 60px;
      background: var(--bg);
      border-top: 1px solid var(--hairline);
    }
    .footer-grid {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 24px;
    }
    .footer-title {
      margin: 0 0 8px;
      font-size: 18px;
      font-weight: 800;
    }
    .footer-meta {
      margin: 0;
      font-size: 14px;
      color: var(--ink-2);
      max-width: 560px;
    }
    .stack-line {
      margin-top: 14px;
      font-size: 12.5px;
      color: var(--muted);
    }
    .footer-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
    }

    /* Lightbox Modal */
    .lightbox {
      position: fixed;
      inset: 0;
      z-index: 200;
      background: rgba(15, 23, 42, 0.88);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 16px;
    }
    .lightbox.open { display: flex; }
    .lightbox-dialog {
      max-width: 1280px;
      width: 100%;
      background: var(--bg);
      border-radius: 10px;
      overflow: hidden;
    }
    .lightbox-top {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 12px 16px;
      border-bottom: 1px solid var(--hairline);
      background: var(--surface-subtle);
      font-size: 13.5px;
      font-weight: 700;
    }
    .lightbox-controls {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }
    .lightbox-body {
      background: #0f172a;
      max-height: 76vh;
      overflow: auto;
      display: flex;
      justify-content: center;
    }
    .lightbox-body img {
      display: block;
      max-width: 100%;
      height: auto;
    }
    .lightbox-caption {
      padding: 12px 16px;
      font-size: 13px;
      color: var(--ink-2);
      border-top: 1px solid var(--hairline);
    }

    /* Tablet Breakpoint (641px - 1024px) */
    @media (max-width: 1024px) {
      .hero-grid,
      .problem-layout,
      .explorer-body,
      .pipeline-detail {
        grid-template-columns: 1fr;
        gap: 28px;
      }
      .metrics-strip {
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 22px 28px;
      }
      .pipeline-steps {
        grid-template-columns: repeat(2, minmax(0, 1fr));
      }
      .spec-col {
        border-left: 0;
        border-top: 1px solid var(--hairline);
        padding-left: 0;
        padding-top: 18px;
      }
      .challenge-row {
        grid-template-columns: minmax(0, 1fr) 210px;
        gap: 10px 24px;
      }
      .challenge-row h3 {
        grid-column: 1 / -1;
      }
      .nav-links { display: none; }
      .btn.mobile-menu-btn { display: inline-flex; }
    }

    /* Mobile Breakpoint (<= 640px) */
    @media (max-width: 640px) {
      .topbar-inner { padding: 10px 16px; gap: 10px; }
      .container { padding: 0 16px; }
      .hero { padding: 32px 0 36px; }
      section.band,
      section.band-feature,
      section.band-compact {
        padding: 48px 0;
      }
      .section-head { margin-bottom: 24px; }
      .metrics-strip {
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 18px 16px;
        margin-top: 32px;
        padding: 20px 0;
      }
      .explorer-tabs {
        flex-wrap: nowrap;
        overflow-x: auto;
        -webkit-overflow-scrolling: touch;
        gap: 16px;
        padding-bottom: 2px;
        scrollbar-width: thin;
      }
      .explorer-tab {
        flex-shrink: 0;
        white-space: nowrap;
        min-height: 44px;
      }
      .pipeline-steps {
        grid-template-columns: 1fr;
        gap: 8px;
      }
      .pipe-btn {
        min-height: 44px;
        padding: 12px 14px;
      }
      .pipeline-detail {
        padding: 20px 16px;
      }
      .challenge-row {
        grid-template-columns: 1fr;
        gap: 10px;
        padding: 20px 0;
      }
      .btn,
      .filter-pill,
      .mobile-menu-btn {
        min-height: 44px;
      }
      .hero-cta {
        flex-direction: column;
      }
      .hero-cta .btn {
        width: 100%;
      }
      .shot-caption {
        flex-direction: column;
        gap: 4px;
      }
      .filter-pills {
        width: 100%;
      }
      .filter-pill {
        flex: 1 1 auto;
      }

      /* Stacked Editorial Table Cards on Mobile (zero sideways table drag) */
      .table-wrap {
        background: transparent;
        overflow-x: visible;
      }
      table.gov-table,
      table.gov-table tbody,
      table.gov-table tr,
      table.gov-table td {
        display: block;
        width: 100%;
      }
      table.gov-table thead {
        position: absolute;
        width: 1px;
        height: 1px;
        overflow: hidden;
        clip: rect(0, 0, 0, 0);
      }
      table.gov-table tr {
        background: var(--bg);
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 12px;
        border: 1px solid var(--hairline);
      }
      table.gov-table td {
        padding: 4px 0;
        border: 0;
      }
      table.gov-table td:first-child {
        font-size: 14.5px;
        padding-bottom: 6px;
      }
      table.gov-table td[data-label]::before {
        content: attr(data-label) ": ";
        font-weight: 600;
        color: var(--muted);
      }
      table.gov-table td[data-label="Status"]::before {
        content: "";
      }
      table.gov-table td[data-label="Status"] {
        padding: 6px 0;
      }
      .footer-actions {
        width: 100%;
      }
      .footer-actions .btn {
        flex: 1 1 auto;
      }
      .lightbox { padding: 8px; }
      .lightbox-controls { width: 100%; }
      .lightbox-controls .btn { flex: 1 1 auto; padding: 0 10px; font-size: 12.5px; }
    }

    @media (prefers-reduced-motion: reduce) {
      html { scroll-behavior: auto; }
      * { transition: none !important; }
    }

    @media print {
      .topbar, .mobile-nav, .progress-track, .explorer-tabs, .explorer-body, .filter-pills, .hero-cta, .shot-zoom-hint, .lightbox {
        display: none !important;
      }
      body { background: #ffffff; font-size: 10.5pt; }
      section.band, section.band-feature, section.band-compact { padding: 20px 0; break-inside: avoid; }
      .print-gallery {
        display: grid;
        grid-template-columns: 1fr;
        gap: 20px;
      }
      .print-item {
        border: 1px solid var(--frame-border);
        border-radius: 8px;
        padding: 14px;
        break-inside: avoid;
      }
      .print-item img {
        width: 100%;
        height: auto;
        border: 1px solid var(--frame-border);
        border-radius: 6px;
        margin-bottom: 10px;
      }
      .print-item h3 { margin: 0 0 6px; font-size: 13pt; }
      .print-item p { margin: 0; font-size: 9.5pt; color: var(--ink-2); }
    }
  </style>
</head>
<body>
  <a href="#top" class="skip-link">Loncat ke konten utama</a>
  <div class="progress-track" aria-hidden="true">
    <div class="progress-fill" id="progressFill"></div>
  </div>

  <header class="topbar">
    <div class="topbar-inner">
      <a href="#top" class="brand">Flood Intelligence Karawang</a>
      <nav class="nav-links" aria-label="Navigasi bagian portofolio">
        <a href="#masalah">Masalah</a>
        <a href="#eksplorasi">Modul Aplikasi</a>
        <a href="#cara-kerja">Alur Data</a>
        <a href="#tantangan">Rekayasa</a>
        <a href="#kejujuran">Tata Kelola</a>
      </nav>
      <div class="topbar-actions">
        <button
          type="button"
          class="btn btn-outline mobile-menu-btn"
          id="mobileMenuBtn"
          aria-expanded="false"
          aria-controls="mobileNav"
        >Menu</button>
        <button type="button" class="btn btn-primary" id="printBtn">Cetak / PDF</button>
      </div>
    </div>
    <nav class="mobile-nav" id="mobileNav" aria-label="Navigasi mobile" hidden>
      <div class="mobile-nav-list">
        <a href="#masalah">01 · Konteks &amp; Masalah</a>
        <a href="#eksplorasi">02 · Jelajah 6 Modul Aplikasi</a>
        <a href="#cara-kerja">03 · Arsitektur &amp; Alur Data</a>
        <a href="#tantangan">04 · Rekayasa Teknis</a>
        <a href="#kejujuran">05 · Kejujuran &amp; Tata Kelola Data</a>
      </div>
    </nav>
  </header>

  <main id="top">
    <!-- HERO -->
    <section class="hero">
      <div class="container">
        <div class="hero-grid">
          <div>
            <div class="meta-line">
              <span><strong>Singgih Hamdani</strong></span>
              <span>Geospatial &amp; Full-Stack Portfolio</span>
              <span>Karawang, Jawa Barat</span>
            </div>
            <h1>
              Platform Intelijen Banjir 2D/3D dengan <span class="accent-phrase">bukti terukur</span> untuk Kabupaten Karawang
            </h1>
            <p class="hero-lead">
              Kabupaten Karawang berada di pertemuan Sungai Citarum dan Cibeet, berbatasan dengan Laut Jawa, serta memiliki 91.456 ha sawah irigasi yang kerap memicu deteksi palsu pada citra satelit. Platform ini menyatukan arsip radar Sentinel-1 9 tahun, 301 laporan resmi BPBD, simulasi fisika 2D Deltares SFINCS, dan prakiraan cuaca BMKG real-time dalam satu aplikasi web.
            </p>
            <div class="hero-cta">
              <a href="#eksplorasi" class="btn btn-primary">Lihat 6 Modul Aplikasi</a>
              <a href="#cara-kerja" class="btn btn-outline">Telusuri Alur Data</a>
            </div>
            <p class="hero-note">
              Seluruh tangkapan layar dan angka di halaman ini diambil langsung dari instans aplikasi aktif.
            </p>
          </div>

          <figure class="shot-figure">
            <button type="button" class="shot-img-btn" data-lightbox-index="0" aria-label="Perbesar tangkapan layar Simulasi Hidrodinamika 2D/3D">
              <img
                id="heroImg"
                src="${shots.scenarios}"
                width="1440"
                height="860"
                fetchpriority="high"
                alt="Tampilan Simulasi Hidrodinamika 2D/3D Deltares SFINCS pada Kabupaten Karawang"
              />
            </button>
            <figcaption class="shot-caption">
              <span>Simulasi 2D/3D Deltares SFINCS (DEMNAS BIG 8 m + SCS Curve Number) dengan komparasi alih fungsi lahan RTRW 2025 (+976 ha genangan dalam).</span>
              <span class="shot-zoom-hint" aria-hidden="true">Klik untuk perbesar</span>
            </figcaption>
          </figure>
        </div>

        <div class="metrics-strip" aria-label="Metrik terukur sistem">
          <div>
            <div class="metric-val">309 desa</div>
            <div class="metric-lbl">Cakupan Administrasi Resmi</div>
            <div class="metric-src">Pemda Karawang (D-01) · 5.674 segmen sungai</div>
          </div>
          <div>
            <div class="metric-val">8 m BIG</div>
            <div class="metric-lbl">DEMNAS Resmi + HAND Internal</div>
            <div class="metric-src">10/10 NLP Float32 · Lolos Sunset Gate</div>
          </div>
          <div>
            <div class="metric-val">+976 ha</div>
            <div class="metric-lbl">Dampak Alih Fungsi RTRW (&gt;0,5 m)</div>
            <div class="metric-src">SFINCS SCS-CN · 65 desa naik · CSI 50,1%</div>
          </div>
          <div>
            <div class="metric-val">3.621 hari</div>
            <div class="metric-lbl">Arsip Hujan + BMKG Live</div>
            <div class="metric-src">CHIRPS V3 2017 sampai 2026 · 5 stasiun</div>
          </div>
        </div>
      </div>
    </section>

    <!-- SECTION 1: PROBLEM & CONTEXT -->
    <section class="band band-subtle band-compact" id="masalah">
      <div class="container">
        <div class="section-head">
          <div class="section-index">01 · Konteks &amp; Permasalahan</div>
          <h2>Mengapa pemetaan banjir Karawang butuh fusi data, bukan satu peta satelit</h2>
          <p>
            Tanpa konteks hidrologi sungai, pasang surut pesisir, dan tata ruang sawah, peta otomatis mudah menyesatkan prioritas penanganan lapangan.
          </p>
        </div>

        <div class="problem-layout">
          <div class="prose">
            <h3>Tiga mekanisme banjir yang saling bertemu</h3>
            <p>
              Di selatan dan tengah (Karangligar, Telukjambe, Klari), banjir dipicu luapan pertemuan Sungai Citarum dan Sungai Cibeet. Di kawasan permukiman dan industri padat, hujan lokal melampaui kapasitas saluran drainase (pluvial). Di pesisir utara (Cibuaya, Tirtajaya, Pakisjaya), dataran rendah berhadapan dengan pasang Laut Jawa (rob) dan backwater muara.
            </p>

            <h3>Dua jebakan analisis satelit murni</h3>
            <p>
              Pertama, radar Sentinel-1 mendeteksi permukaan air halus, sehingga sawah irigasi saat musim tanam dan tambak pesisir sering tertandai sebagai banjir apabila tidak dipisahkan dengan data RTRW resmi.
            </p>
            <p>
              Kedua, sinyal radar memantul ganda di antara dinding bangunan rapat (double-bounce), menciptakan titik buta di kawasan perumahan padat yang justru rutin tergenang dalam catatan BPBD.
            </p>
          </div>

          <aside class="approach-col" aria-label="Pendekatan inti yang dibangun">
            <h3>Empat jawaban yang dibangun di platform ini</h3>
            <ul class="fact-list">
              <li>
                <span class="fact-title">Bukti terpisah (E1 + E2 + E3)</span>
                Menyajikan deteksi satelit 10 m, arsip resmi BPBD, dan konteks fisik secara berdampingan tanpa menyembunyikan data di balik skor gelap.
              </li>
              <li>
                <span class="fact-title">Pemisahan sawah dan tambak resmi RTRW 2025</span>
                Mengecualikan 8.217 ha tambak pesisir dan memisahkan 91.456 ha sawah KP2B dari antrean prioritas permukiman.
              </li>
              <li>
                <span class="fact-title">Simulasi fisika 2D nyata (Deltares SFINCS)</span>
                Menghitung kedalaman air h(t) dan kecepatan aliran v(t) per langkah waktu dari hulu sungai, hujan lokal, dan pasang laut.
              </li>
              <li>
                <span class="fact-title">Pantauan cuaca Hulu vs Hilir Citarum</span>
                Menyandingkan prakiraan 7 hari BMKG dan Open-Meteo di Hulu Bandung, Waduk Jatiluhur, dan Hilir Karawang di atas arsip 10 tahun.
              </li>
            </ul>
          </aside>
        </div>
      </div>
    </section>

    <!-- SECTION 2: INTERACTIVE PRODUCT EXPLORER -->
    <section class="band band-feature" id="eksplorasi">
      <div class="container">
        <div class="section-head">
          <div class="section-index">02 · Jelajah Modul Aplikasi</div>
          <h2>Enam ruang kerja nyata dari layar aplikasi aktif</h2>
          <p>
            Pilih modul di bawah untuk meninjau tangkapan layar aktual, manfaat utamanya, serta catatan teknis opsional. Klik gambar mana pun untuk membuka tampilan penuh.
          </p>
        </div>

        <div class="explorer-tabs" role="tablist" aria-label="Pilih modul aplikasi">
          ${modulesData
            .map(
              (m, idx) => `
            <button
              type="button"
              role="tab"
              class="explorer-tab"
              id="tab-${m.id}"
              aria-selected="${idx === 0 ? "true" : "false"}"
              aria-controls="panel-explorer"
              data-module-idx="${idx}"
            >${m.tab}</button>`,
            )
            .join("")}
        </div>

        <div class="explorer-body" id="panel-explorer" role="tabpanel" aria-labelledby="tab-${modulesData[0].id}">
          <figure class="shot-figure">
            <button type="button" class="shot-img-btn" id="expImgBtn" data-lightbox-index="0" aria-label="Perbesar tangkapan layar modul aktif">
              <img id="expImg" src="${PLACEHOLDER_SVG}" width="1440" height="860" alt="${modulesData[0].alt}" />
            </button>
            <figcaption class="shot-caption">
              <span id="expCaption">${modulesData[0].caption}</span>
              <span class="shot-zoom-hint" aria-hidden="true">Klik untuk perbesar</span>
            </figcaption>
          </figure>

          <div class="explorer-copy">
            <span class="module-kicker" id="expCategory">${modulesData[0].category}</span>
            <h3 id="expTitle">${modulesData[0].title}</h3>
            <p id="expSummary">${modulesData[0].summary}</p>
            <ul class="highlight-list" id="expHighlights">
              ${modulesData[0].highlights.map((h) => `<li>${h}</li>`).join("")}
            </ul>
            <details class="tech-details" id="expTechDetails">
              <summary>Catatan teknis untuk engineer</summary>
              <p id="expTechNote">${modulesData[0].techNote}</p>
            </details>
          </div>
        </div>

        <noscript>
          <p style="margin-top:16px;font-size:13px;color:var(--muted);">Aktifkan JavaScript untuk berpindah antar 6 modul dan membuka perbesaran layar penuh.</p>
        </noscript>

        <!-- Print-only full gallery populated once from SHOTS -->
        <div class="print-gallery" id="printGallery" aria-hidden="true"></div>
      </div>
    </section>

    <!-- SECTION 3: INTERACTIVE PIPELINE EXPLORER -->
    <section class="band band-subtle" id="cara-kerja">
      <div class="container">
        <div class="section-head">
          <div class="section-index">03 · Arsitektur &amp; Alur Data</div>
          <h2>Empat tahap dari satelit dan solver hingga browser</h2>
          <p>
            Pilih tiap tahap untuk melihat cara data spasial, raster berkapasitas besar, dan API cuaca publik diolah secara terukur pada infrastruktur Docker ringan.
          </p>
        </div>

        <div class="pipeline-steps" role="tablist" aria-label="Tahapan alur data">
          ${pipelineStages
            .map(
              (st, idx) => `
            <button
              type="button"
              role="tab"
              class="pipe-btn"
              id="pipe-tab-${idx}"
              aria-selected="${idx === 0 ? "true" : "false"}"
              aria-controls="pipeDetail"
              data-pipe-idx="${idx}"
            >
              <span class="pipe-num">Tahap ${st.step}</span>
              <span class="pipe-title">${st.title}</span>
              <span class="pipe-short">${st.short}</span>
            </button>`,
            )
            .join("")}
        </div>

        <div class="pipeline-detail" id="pipeDetail" role="tabpanel" aria-labelledby="pipe-tab-0">
          <div>
            <h3 id="pipeTitle">Tahap ${pipelineStages[0].step}: ${pipelineStages[0].title}</h3>
            <p id="pipeDesc">${pipelineStages[0].detail}</p>
          </div>
          <div class="spec-col">
            <h4>Spesifikasi &amp; hasil terukur</h4>
            <ul id="pipeSpecs">
              ${pipelineStages[0].specs.map((sp) => `<li>${sp}</li>`).join("")}
            </ul>
          </div>
        </div>
      </div>
    </section>

    <!-- SECTION 4: ENGINEERING CHALLENGES SOLVED -->
    <section class="band" id="tantangan">
      <div class="container">
        <div class="section-head">
          <div class="section-index">04 · Rekayasa Teknis</div>
          <h2>Empat masalah produksi yang diselesaikan lewat pengukuran</h2>
          <p>
            Keputusan teknis inti yang memisahkan sistem ini dari sekadar demo antarmuka.
          </p>
        </div>

        <div class="challenge-list">
          <article class="challenge-row">
            <h3>Kalibrasi Radar SAR 10 m dan Stabilitas Memori</h3>
            <p>
              Deteksi awal Sentinel-1 menghasilkan 71,9 MB poligon yang bising dan memicu kehabisan memori pada container API 1 GB. Pemrosesan diganti ke NumPy terindeks dengan koridor sungai 120 m, penyangga permukiman 100 m, dan batching ORM 200 baris.
            </p>
            <div class="challenge-outcome">
              Recall: 21,2% -&gt; 33,3%<br />
              F1 Score: 20,1% -&gt; 36,7%<br />
              GeoJSON: 71,9 -&gt; 15,15 MB<br />
              Tambak palsu: 0 poligon
            </div>
          </article>

          <article class="challenge-row">
            <h3>Memunculkan Desa Titik Buta Permukiman Padat</h3>
            <p>
              Desa padat seperti Sukamakmur (12 laporan BPBD) dan Mekarmulya (9 laporan BPBD) sempat hilang dari peringkat karena pantulan ganda sinyal radar pada atap bangunan. Query peringkat diubah menjadi FULL OUTER JOIN antara bukti satelit E1 dan arsip BPBD E2.
            </p>
            <div class="challenge-outcome">
              Desa terpantau: 138 -&gt; 195<br />
              Desa blind spot: +57 desa<br />
              Filter bukti: E1+E2 / E2 / E1
            </div>
          </article>

          <article class="challenge-row">
            <h3>Konversi NetCDF SFINCS 2D dan Masking Daratan</h3>
            <p>
              Keluaran mentah Deltares SFINCS v2.5.0 menyertakan sel batas Laut Jawa dan nilai non-aktif (-99999). Konverter membaca koordinat 2D x/y secara langsung, menyaring wilayah daratan resmi Karawang, dan menyimpan 19 Float32 COG plus koordinat puncak tiap desa.
            </p>
            <div class="challenge-outcome">
              Sel aktif: 235.861 (SCS-CN)<br />
              Stabilitas CFL: dt 5,844 dtk<br />
              Dampak RTRW &gt;0,5 m: +976 ha<br />
              Validasi spasial: CSI 50,1%
            </div>
          </article>

          <article class="challenge-row">
            <h3>Integrasi API Publik BMKG dan Open-Meteo Andal</h3>
            <p>
              Pengujian dari Docker menemukan bahwa API BMKG mengirim redirect HTTP 301 sebelum JSON cuaca 3-jaman. Proxy backend mengaktifkan follow_redirects, mengambil BMKG dan Open-Meteo paralel dengan cache 15 menit, dan tetap melayani salah satu sumber saat terjadi timeout.
            </p>
            <div class="challenge-outcome">
              Titik pantau: 5 stasiun DAS<br />
              Cache respons: TTL 15 menit<br />
              Tes otomatis: 109 + 43 lulus
            </div>
          </article>
        </div>
      </div>
    </section>

    <!-- SECTION 5: SCIENTIFIC HONESTY & DATA GOVERNANCE -->
    <section class="band band-subtle band-compact" id="kejujuran">
      <div class="container">
        <div class="section-head">
          <div class="section-index">05 · Kejujuran Ilmiah &amp; Tata Kelola</div>
          <h2>Pemisahan transparan antara data resmi dan komponen prototipe</h2>
          <p>
            Dalam sistem kebencanaan, menyamarkan data perkiraan sebagai peta resmi berbahaya bagi keputusan lapangan. Status operasional setiap sumber data dikunci sampai tingkat constraint database.
          </p>
        </div>

        <div class="filter-row">
          <div class="filter-pills" role="group" aria-label="Filter status data">
            <button type="button" class="filter-pill" data-gov-filter="all" aria-pressed="true">Semua (${governanceRows.length})</button>
            <button type="button" class="filter-pill" data-gov-filter="official" aria-pressed="false">Resmi / Publik (${governanceRows.filter((r) => r.status === "official").length})</button>
            <button type="button" class="filter-pill" data-gov-filter="prototype" aria-pressed="false">Prototype (${governanceRows.filter((r) => r.status === "prototype").length})</button>
          </div>
          <span class="gov-live" id="govStatusLive" aria-live="polite">Menampilkan ${governanceRows.length} dari ${governanceRows.length} sumber data.</span>
        </div>

        <div class="table-wrap">
          <table class="gov-table">
            <thead>
              <tr>
                <th scope="col">Layer / Modul</th>
                <th scope="col">Sumber Aktif</th>
                <th scope="col">Status</th>
                <th scope="col">Catatan &amp; Syarat Produksi</th>
              </tr>
            </thead>
            <tbody id="govTbody">
              ${governanceRows
                .map(
                  (r) => `
                <tr data-status="${r.status}">
                  <td>${r.name}</td>
                  <td data-label="Sumber">${r.source}</td>
                  <td data-label="Status"><span class="status-badge ${r.status === "official" ? "status-official" : "status-prototype"}">${r.statusLabel}</span></td>
                  <td data-label="Catatan">${r.note}</td>
                </tr>`,
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="container">
      <div class="footer-grid">
        <div>
          <h2 class="footer-title">Flood Intelligence Platform (Kabupaten Karawang)</h2>
          <p class="footer-meta">
            Dikembangkan oleh <strong>Singgih Hamdani</strong> sebagai studi kasus sistem informasi geospasial dan pemodelan banjir 2D/3D yang dapat diaudit. Dokumentasi arsitektur dan sesi demo tersedia melalui email.
          </p>
          <div class="stack-line">
            Next.js 16 · React · TypeScript · MapLibre GL JS · FastAPI · PostgreSQL 17 / PostGIS 3.5 · TiTiler · Deltares SFINCS v2.5.0 · Google Earth Engine · Docker Compose
          </div>
        </div>
        <div class="footer-actions">
          <button type="button" class="btn btn-outline" id="footerPrintBtn">Cetak / Simpan PDF</button>
          <a class="btn btn-primary" href="mailto:singgihhamdani4@gmail.com">singgihhamdani4@gmail.com</a>
        </div>
      </div>
    </div>
  </footer>

  <!-- Full-Screen Lightbox Modal -->
  <div class="lightbox" id="lightbox" role="dialog" aria-modal="true" aria-labelledby="lbTitle" aria-hidden="true">
    <div class="lightbox-dialog">
      <div class="lightbox-top">
        <span id="lbTitle">Pratinjau Layar</span>
        <div class="lightbox-controls">
          <button type="button" class="btn btn-outline" id="lbPrev" aria-label="Gambar sebelumnya">Sebelumnya</button>
          <button type="button" class="btn btn-outline" id="lbNext" aria-label="Gambar berikutnya">Berikutnya</button>
          <button type="button" class="btn btn-primary" id="lbClose" aria-label="Tutup perbesaran">Tutup (Esc)</button>
        </div>
      </div>
      <div class="lightbox-body">
        <img id="lbImg" src="${PLACEHOLDER_SVG}" width="1440" height="860" alt="" />
      </div>
      <div class="lightbox-caption" id="lbCaption"></div>
    </div>
  </div>

  <script>
    (function () {
      const heroImgEl = document.getElementById("heroImg");
      const SHOTS = Object.assign(
        { scenarios: heroImgEl ? heroImgEl.getAttribute("src") || "" : "" },
        ${JSON.stringify(jsShots)}
      );
      const MODULES = ${JSON.stringify(modulesData)}.map(function (m) {
        return Object.assign({}, m, { image: SHOTS[m.shotKey] });
      });
      const PIPELINE = ${JSON.stringify(pipelineStages)};

      // Hydrate Print Gallery from single deduplicated SHOTS dictionary
      const printGallery = document.getElementById("printGallery");
      if (printGallery) {
        MODULES.forEach(function (m, idx) {
          const art = document.createElement("article");
          art.className = "print-item";
          const im = document.createElement("img");
          im.src = m.image;
          im.width = 1440;
          im.height = 860;
          im.alt = m.alt;
          const h3 = document.createElement("h3");
          h3.textContent = (idx + 1) + ". " + m.title;
          const p = document.createElement("p");
          p.textContent = m.summary;
          art.appendChild(im);
          art.appendChild(h3);
          art.appendChild(p);
          printGallery.appendChild(art);
        });
      }

      // 1. Reading progress bar
      const progressFill = document.getElementById("progressFill");
      function updateProgress() {
        const scrollTop = window.scrollY || document.documentElement.scrollTop;
        const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        const pct = Math.min(100, Math.max(0, (scrollTop / maxScroll) * 100));
        if (progressFill) progressFill.style.width = pct.toFixed(1) + "%";
      }
      window.addEventListener("scroll", updateProgress, { passive: true });
      updateProgress();

      // 2. Accessible Mobile Navigation Drawer (R-03, R-32)
      const mobileMenuBtn = document.getElementById("mobileMenuBtn");
      const mobileNav = document.getElementById("mobileNav");
      function setMobileMenu(open) {
        if (!mobileMenuBtn || !mobileNav) return;
        mobileMenuBtn.setAttribute("aria-expanded", open ? "true" : "false");
        mobileMenuBtn.textContent = open ? "Tutup" : "Menu";
        mobileNav.classList.toggle("open", open);
        if (open) {
          mobileNav.removeAttribute("hidden");
        } else {
          mobileNav.setAttribute("hidden", "");
        }
      }
      if (mobileMenuBtn && mobileNav) {
        mobileMenuBtn.addEventListener("click", function () {
          const isOpen = mobileMenuBtn.getAttribute("aria-expanded") === "true";
          setMobileMenu(!isOpen);
        });
        mobileNav.querySelectorAll("a").forEach(function (link) {
          link.addEventListener("click", function () {
            setMobileMenu(false);
          });
        });
        document.addEventListener("keydown", function (ev) {
          if (ev.key === "Escape" && mobileMenuBtn.getAttribute("aria-expanded") === "true") {
            setMobileMenu(false);
            mobileMenuBtn.focus();
          }
        });
      }

      // 3. Active Section Scroll-Spy (aria-current="location")
      const sectionIds = ["masalah", "eksplorasi", "cara-kerja", "tantangan", "kejujuran"];
      const allNavLinks = Array.from(document.querySelectorAll(".nav-links a, .mobile-nav a"));
      function setActiveNav(id) {
        allNavLinks.forEach(function (a) {
          if (id && a.getAttribute("href") === "#" + id) {
            a.setAttribute("aria-current", "location");
          } else {
            a.removeAttribute("aria-current");
          }
        });
      }
      if ("IntersectionObserver" in window) {
        const observer = new IntersectionObserver(
          function (entries) {
            if ((window.scrollY || 0) < 220) {
              setActiveNav("");
              return;
            }
            entries.forEach(function (entry) {
              if (entry.isIntersecting && entry.target.id) {
                setActiveNav(entry.target.id);
              }
            });
          },
          { rootMargin: "-25% 0px -60% 0px", threshold: 0.01 }
        );
        sectionIds.forEach(function (id) {
          const el = document.getElementById(id);
          if (el) observer.observe(el);
        });
        window.addEventListener("scroll", function () {
          if ((window.scrollY || 0) < 220) setActiveNav("");
        }, { passive: true });
      }

      // 4. Print buttons
      [document.getElementById("printBtn"), document.getElementById("footerPrintBtn")].forEach(function (b) {
        if (b) {
          b.addEventListener("click", function () {
            window.print();
          });
        }
      });

      // 5. Interactive 6-module explorer with ArrowLeft/ArrowRight keyboard support (R-32)
      const expTabs = Array.from(document.querySelectorAll(".explorer-tab"));
      const expPanel = document.getElementById("panel-explorer");
      const expCategory = document.getElementById("expCategory");
      const expTitle = document.getElementById("expTitle");
      const expSummary = document.getElementById("expSummary");
      const expHighlights = document.getElementById("expHighlights");
      const expTechDetails = document.getElementById("expTechDetails");
      const expTechNote = document.getElementById("expTechNote");
      const expImg = document.getElementById("expImg");
      const expCaption = document.getElementById("expCaption");
      const expImgBtn = document.getElementById("expImgBtn");

      function selectModule(idx) {
        const m = MODULES[idx];
        if (!m) return;
        expTabs.forEach(function (btn, i) {
          btn.setAttribute("aria-selected", i === idx ? "true" : "false");
          btn.setAttribute("tabindex", i === idx ? "0" : "-1");
        });
        if (expPanel) expPanel.setAttribute("aria-labelledby", "tab-" + m.id);
        if (expCategory) expCategory.textContent = m.category;
        if (expTitle) expTitle.textContent = m.title;
        if (expSummary) expSummary.textContent = m.summary;
        if (expCaption) expCaption.textContent = m.caption;
        if (expTechNote) expTechNote.textContent = m.techNote;
        if (expTechDetails) expTechDetails.removeAttribute("open");
        if (expImg) {
          expImg.src = m.image;
          expImg.alt = m.alt;
        }
        if (expImgBtn) expImgBtn.setAttribute("data-lightbox-index", String(idx));
        if (expHighlights) {
          expHighlights.innerHTML = "";
          m.highlights.forEach(function (item) {
            const li = document.createElement("li");
            li.textContent = item;
            expHighlights.appendChild(li);
          });
        }
      }

      expTabs.forEach(function (btn, i) {
        btn.addEventListener("click", function () {
          selectModule(i);
        });
        btn.addEventListener("keydown", function (ev) {
          if (ev.key === "ArrowRight") {
            ev.preventDefault();
            const next = (i + 1) % expTabs.length;
            selectModule(next);
            expTabs[next].focus();
          } else if (ev.key === "ArrowLeft") {
            ev.preventDefault();
            const prev = (i - 1 + expTabs.length) % expTabs.length;
            selectModule(prev);
            expTabs[prev].focus();
          }
        });
      });
      selectModule(0);

      // 6. Interactive 4-stage pipeline explorer with complete ARIA linkage
      const pipeBtns = Array.from(document.querySelectorAll(".pipe-btn"));
      const pipeDetail = document.getElementById("pipeDetail");
      const pipeTitle = document.getElementById("pipeTitle");
      const pipeDesc = document.getElementById("pipeDesc");
      const pipeSpecs = document.getElementById("pipeSpecs");

      function selectPipe(idx) {
        const st = PIPELINE[idx];
        if (!st) return;
        pipeBtns.forEach(function (btn, i) {
          btn.setAttribute("aria-selected", i === idx ? "true" : "false");
          btn.setAttribute("tabindex", i === idx ? "0" : "-1");
        });
        if (pipeDetail) pipeDetail.setAttribute("aria-labelledby", "pipe-tab-" + idx);
        if (pipeTitle) pipeTitle.textContent = "Tahap " + st.step + ": " + st.title;
        if (pipeDesc) pipeDesc.textContent = st.detail;
        if (pipeSpecs) {
          pipeSpecs.innerHTML = "";
          st.specs.forEach(function (sp) {
            const li = document.createElement("li");
            li.textContent = sp;
            pipeSpecs.appendChild(li);
          });
        }
      }

      pipeBtns.forEach(function (btn, i) {
        btn.addEventListener("click", function () {
          selectPipe(i);
        });
        btn.addEventListener("keydown", function (ev) {
          if (ev.key === "ArrowRight") {
            ev.preventDefault();
            const next = (i + 1) % pipeBtns.length;
            selectPipe(next);
            pipeBtns[next].focus();
          } else if (ev.key === "ArrowLeft") {
            ev.preventDefault();
            const prev = (i - 1 + pipeBtns.length) % pipeBtns.length;
            selectPipe(prev);
            pipeBtns[prev].focus();
          }
        });
      });
      selectPipe(0);

      // 7. Data Governance Filter with accessible live-region count
      const govBtns = Array.from(document.querySelectorAll("[data-gov-filter]"));
      const govRows = Array.from(document.querySelectorAll("#govTbody tr"));
      const govStatusLive = document.getElementById("govStatusLive");

      govBtns.forEach(function (btn) {
        btn.addEventListener("click", function () {
          const filter = btn.getAttribute("data-gov-filter") || "all";
          govBtns.forEach(function (b) {
            b.setAttribute("aria-pressed", b === btn ? "true" : "false");
          });
          let shown = 0;
          govRows.forEach(function (row) {
            const st = row.getAttribute("data-status");
            const visible = filter === "all" || st === filter;
            row.style.display = visible ? "" : "none";
            if (visible) shown += 1;
          });
          if (govStatusLive) {
            govStatusLive.textContent =
              "Menampilkan " + shown + " dari " + govRows.length + " sumber data.";
          }
        });
      });

      // 8. Accessible Full-Screen Lightbox Viewer with focus trap (R-32)
      const lightbox = document.getElementById("lightbox");
      const lbTitle = document.getElementById("lbTitle");
      const lbImg = document.getElementById("lbImg");
      const lbCaption = document.getElementById("lbCaption");
      const lbPrev = document.getElementById("lbPrev");
      const lbNext = document.getElementById("lbNext");
      const lbClose = document.getElementById("lbClose");
      const lbFocusables = [lbPrev, lbNext, lbClose].filter(Boolean);
      let lbIdx = 0;
      let lastTrigger = null;

      function renderLightbox(idx) {
        lbIdx = (idx + MODULES.length) % MODULES.length;
        const m = MODULES[lbIdx];
        if (lbTitle) lbTitle.textContent = (lbIdx + 1) + "/" + MODULES.length + " · " + m.tab;
        if (lbImg) {
          lbImg.src = m.image;
          lbImg.alt = m.alt;
        }
        if (lbCaption) lbCaption.textContent = m.caption;
      }

      function openLightbox(idx, trigger) {
        lastTrigger = trigger || null;
        renderLightbox(idx);
        if (lightbox) {
          lightbox.classList.add("open");
          lightbox.setAttribute("aria-hidden", "false");
          document.body.style.overflow = "hidden";
        }
        if (lbClose) lbClose.focus();
      }

      function closeLightbox() {
        if (lightbox) {
          lightbox.classList.remove("open");
          lightbox.setAttribute("aria-hidden", "true");
          document.body.style.overflow = "";
        }
        if (lastTrigger && typeof lastTrigger.focus === "function") {
          lastTrigger.focus();
        }
      }

      document.addEventListener("click", function (ev) {
        const target = ev.target && ev.target.closest ? ev.target.closest("[data-lightbox-index]") : null;
        if (target) {
          const idx = Number(target.getAttribute("data-lightbox-index") || 0);
          openLightbox(idx, target);
        }
      });

      if (lbPrev) lbPrev.addEventListener("click", function () { renderLightbox(lbIdx - 1); });
      if (lbNext) lbNext.addEventListener("click", function () { renderLightbox(lbIdx + 1); });
      if (lbClose) lbClose.addEventListener("click", closeLightbox);
      if (lightbox) {
        lightbox.addEventListener("click", function (ev) {
          if (ev.target === lightbox) closeLightbox();
        });
      }
      document.addEventListener("keydown", function (ev) {
        if (!lightbox || !lightbox.classList.contains("open")) return;
        if (ev.key === "Escape") closeLightbox();
        if (ev.key === "ArrowLeft") renderLightbox(lbIdx - 1);
        if (ev.key === "ArrowRight") renderLightbox(lbIdx + 1);
        if (ev.key === "Tab" && lbFocusables.length > 0) {
          const first = lbFocusables[0];
          const last = lbFocusables[lbFocusables.length - 1];
          if (ev.shiftKey && document.activeElement === first) {
            ev.preventDefault();
            last.focus();
          } else if (!ev.shiftKey && document.activeElement === last) {
            ev.preventDefault();
            first.focus();
          }
        }
      });
    })();
  </script>
</body>
</html>
`;

  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
  fs.writeFileSync(OUT_FILE, html, "utf-8");

  const sizeMb = (fs.statSync(OUT_FILE).size / (1024 * 1024)).toFixed(2);
  const emDashCount = (html.match(/—/g) || []).length;
  const githubCount = (html.match(/github/gi) || []).length;
  const fakeAppUrlCount = (html.match(/app\/ranking|app\/catalog/g) || []).length;
  const blurCount = (html.match(/backdrop-filter/g) || []).length;
  console.log(`Generated standalone portfolio: ${OUT_FILE}`);
  console.log(
    `File size: ${sizeMb} MB | Em-dash: ${emDashCount} | GitHub refs: ${githubCount} | Fake app/* paths: ${fakeAppUrlCount} | backdrop-filter: ${blurCount}`,
  );
}

main();
