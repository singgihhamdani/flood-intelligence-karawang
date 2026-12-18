/**
 * LinkedIn showcase visual kit generator for Flood Intelligence Platform.
 *
 * Uses the already-captured high-DPI (2880px-wide) screenshots from
 * `docs/product-knowledge/assets/` and renders pixel-exact, editorial-grade
 * assets matching LinkedIn's recommended dimensions:
 *   1. `docs/linkedin/carousel-4x5/slide-01..10.png` — 1080 x 1350 px (4:5)
 *   2. `docs/linkedin/LINKEDIN_CAROUSEL_1080x1350.pdf` — 10-page 4:5 PDF for LinkedIn Document Post
 *   3. `docs/linkedin/feed-1200x627-cover.png` — 1200 x 627 px (1.91:1) cover / Featured / link banner
 *   4. `docs/linkedin/feed-1080x1080/01..06.png` — 1080 x 1080 px (1:1) multi-image grid pack
 *
 * Usage:
 *   pnpm --dir apps/web run screenshots:linkedin
 */

import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "..", "..");
const SRC_ASSETS = path.join(REPO_ROOT, "docs", "product-knowledge", "assets");
const OUT_ROOT = path.join(REPO_ROOT, "docs", "linkedin");
const OUT_CAROUSEL = path.join(OUT_ROOT, "carousel-4x5");
const OUT_SQUARE = path.join(OUT_ROOT, "feed-1080x1080");

const AUTHOR_NAME = "Singgih Hamdani Ma'ruf";
const MAX_LINKEDIN_IMAGE_BYTES = 5 * 1024 * 1024;

function resolveBrowserChannel() {
  if (process.env.PLAYWRIGHT_CHANNEL) {
    return process.env.PLAYWRIGHT_CHANNEL;
  }
  if (fs.existsSync(chromium.executablePath())) {
    return undefined;
  }
  if (process.platform === "win32") {
    if (fs.existsSync("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe")) {
      return "chrome";
    }
    if (fs.existsSync("C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe")) {
      return "msedge";
    }
  }
  return undefined;
}

function assetUrl(filename) {
  const full = path.join(SRC_ASSETS, filename);
  if (!fs.existsSync(full)) {
    throw new Error(`Missing source screenshot: ${full}. Run screenshots:product first.`);
  }
  return pathToFileURL(full).href;
}

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function browserFrame(src, routeLabel, { maxHeight = 0, shadow = "light" } = {}) {
  const imgStyle =
    maxHeight > 0
      ? `width: 100%; height: ${maxHeight}px; object-fit: cover; object-position: top center; display: block;`
      : `width: 100%; height: auto; display: block;`;
  const frameClass = shadow === "dark" ? "browser-frame browser-frame-dark" : "browser-frame";
  return `
    <div class="${frameClass}">
      <div class="browser-bar">
        <div class="browser-dots">
          <span class="dot"></span>
          <span class="dot"></span>
          <span class="dot"></span>
        </div>
        <div class="browser-route">${escapeHtml(routeLabel)}</div>
        <div class="browser-tag">Prototype · Live UI</div>
      </div>
      <div class="browser-body">
        <img src="${src}" alt="${escapeHtml(routeLabel)}" style="${imgStyle}" />
      </div>
    </div>
  `;
}

function footerHtml(index, total, { dark = false, showSwipe = true } = {}) {
  const cls = dark ? "slide-footer slide-footer-dark" : "slide-footer";
  const pageTag = `${String(index).padStart(2, "0")} / ${String(total).padStart(2, "0")}`;
  return `
    <footer class="${cls}">
      <div class="footer-left">
        <span class="brand-mark-sm"></span>
        <span><strong>Flood Intelligence Platform</strong> · Prototype Non-Komersial</span>
      </div>
      <div class="footer-right">
        <span>By <strong>${escapeHtml(AUTHOR_NAME)}</strong></span>
        <span class="footer-sep">·</span>
        <span class="footer-page">${pageTag}${showSwipe ? " &nbsp;→" : ""}</span>
      </div>
    </footer>
  `;
}

function topoSvg(opacity = 0.09) {
  return `
    <svg class="topo-bg" viewBox="0 0 1080 1350" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true" style="opacity:${opacity}">
      <path d="M-80 210C140 120 260 320 490 250C720 180 860 60 1160 150" stroke="#7DD3FC" stroke-width="1.5"/>
      <path d="M-80 260C160 175 280 375 510 300C740 225 890 110 1160 205" stroke="#7DD3FC" stroke-width="1.5"/>
      <path d="M-80 315C180 235 305 430 535 350C765 270 910 165 1160 260" stroke="#7DD3FC" stroke-width="1.2"/>
      <path d="M-100 1060C160 980 320 1160 580 1090C820 1025 940 930 1180 1020" stroke="#38BDF8" stroke-width="1.5"/>
      <path d="M-100 1120C180 1040 340 1215 600 1145C840 1080 960 985 1180 1080" stroke="#38BDF8" stroke-width="1.2"/>
      <circle cx="920" cy="140" r="220" stroke="#38BDF8" stroke-width="1"/>
      <circle cx="920" cy="140" r="165" stroke="#38BDF8" stroke-width="1"/>
      <circle cx="920" cy="140" r="110" stroke="#38BDF8" stroke-width="1"/>
    </svg>
  `;
}

function buildCarouselHtml() {
  const imgOverview = assetUrl("01-overview-dashboard.png");
  const imgMap2d = assetUrl("02-map-2d-karawang-citarum.png");
  const imgMap3d = assetUrl("03-map-3d-hotspot-buildings.png");
  const imgHotspots = assetUrl("04-hotspots-detail-audit.png");
  const imgRanking = assetUrl("05-village-ranking-transparent.png");
  const imgRainfall = assetUrl("06-rainfall-citarum-analysis.png");
  const imgCatalog = assetUrl("07-data-catalog-qa.png");

  const total = 10;

  const slides = [
    // 01 — Cover
    `
    <section class="slide slide-dark" data-name="slide-01-cover">
      ${topoSvg(0.14)}
      <div class="slide-inner cover-inner">
        <div class="cover-top">
          <div class="eyebrow eyebrow-dark">
            <span class="pulse-dot"></span>
            GEOSPATIAL DECISION SUPPORT · PROTOTYPE P5
          </div>
          <h1 class="cover-title">Flood Intelligence<br/>Platform</h1>
          <p class="cover-lead">
            Platform geospasial pendukung keputusan untuk memetakan <strong>titik rawan genangan</strong>, paparan permukiman, &amp; hidrologi DAS berbasis <strong>bukti transparan (E1/E2/E3)</strong>.
          </p>
          <div class="chip-row">
            <span class="chip chip-dark">Pilot: Kab. Karawang &amp; DAS Citarum</span>
            <span class="chip chip-dark">Config-Driven Multi-Wilayah</span>
            <span class="chip chip-accent">2D &amp; 3D WebGIS</span>
          </div>
        </div>

        <div class="cover-hero">
          ${browserFrame(imgMap3d, "flood-intelligence / map?mode=3d", { maxHeight: 590, shadow: "dark" })}
        </div>

        <div class="cover-metrics">
          <div class="metric-box">
            <div class="metric-val">1.980</div>
            <div class="metric-lbl">Poligon kandidat Sentinel-1<br/><span>(434 permukiman · 1.546 sawah)</span></div>
          </div>
          <div class="metric-box">
            <div class="metric-val">309</div>
            <div class="metric-lbl">Desa/kelurahan &amp; 10 sub-DAS<br/><span>(cakupan hulu–hilir Citarum)</span></div>
          </div>
          <div class="metric-box">
            <div class="metric-val">10</div>
            <div class="metric-lbl">Dataset terdaftar &amp; QA PostGIS<br/><span>(126.000 baris hujan CHIRPS)</span></div>
          </div>
        </div>

        ${footerHtml(1, total, { dark: true, showSwipe: true })}
      </div>
    </section>
    `,

    // 02 — Problem & Principles
    `
    <section class="slide slide-light" data-name="slide-02-problem-principles">
      <div class="slide-inner">
        <div class="header-block">
          <div class="eyebrow">02 / 10 · LATAR BELAKANG &amp; PRINSIP</div>
          <h2 class="slide-title">Mengapa tidak sekadar<br/>“dashboard peta banjir”?</h2>
          <p class="slide-lead">
            Banyak peta kebencanaan tersandung oleh bias sawah, skor kotak hitam, dan angka prediksi yang tidak punya dasar model. Platform ini dirancang untuk mengoreksi tiga masalah tersebut.
          </p>
        </div>

        <div class="contrast-stack">
          <div class="contrast-card">
            <div class="contrast-num">01</div>
            <div class="contrast-grid">
              <div class="contrast-col bad">
                <div class="mini-label bad-label">MASALAH UMUM</div>
                <div class="contrast-heading">Sawah &amp; tambak terbaca banjir</div>
                <p>Di wilayah agraris/pesisir, genangan irigasi rutin memicu <em>false positive</em> dan menenggelamkan titik rawan permukiman.</p>
              </div>
              <div class="contrast-arrow">→</div>
              <div class="contrast-col good">
                <div class="mini-label good-label">PENDEKATAN PLATFORM</div>
                <div class="contrast-heading">Baseline musiman &amp; pemisahan lahan</div>
                <p>Deteksi anomali Sentinel-1 3 tahun memisahkan default <strong>1.546 poligon sawah</strong> dari <strong>434 permukiman &amp; campuran</strong>.</p>
              </div>
            </div>
          </div>

          <div class="contrast-card">
            <div class="contrast-num">02</div>
            <div class="contrast-grid">
              <div class="contrast-col bad">
                <div class="mini-label bad-label">MASALAH UMUM</div>
                <div class="contrast-heading">Klaim angka melampaui data</div>
                <p>Dashboard kerap menampilkan kedalaman (cm), <em>lead time</em>, atau probabilitas banjir tanpa model hidraulika terkalibrasi.</p>
              </div>
              <div class="contrast-arrow">→</div>
              <div class="contrast-col good">
                <div class="mini-label good-label">PENDEKATAN PLATFORM</div>
                <div class="contrast-heading">Truthful UI &amp; label ketidakpastian</div>
                <p>Frekuensi disebut <strong>statistik deskriptif historis</strong>. Data yang belum tersedia tampil jujur <strong>“Data belum tersedia”</strong>.</p>
              </div>
            </div>
          </div>

          <div class="contrast-card">
            <div class="contrast-num">03</div>
            <div class="contrast-grid">
              <div class="contrast-col bad">
                <div class="mini-label bad-label">MASALAH UMUM</div>
                <div class="contrast-heading">Kode terkunci ke satu daerah</div>
                <p>Koordinat UTM, batas wilayah, dan parameter metode sering di-<em>hardcode</em> sehingga mahal diadaptasi ke kabupaten/kota lain.</p>
              </div>
              <div class="contrast-arrow">→</div>
              <div class="contrast-col good">
                <div class="mini-label good-label">PENDEKATAN PLATFORM</div>
                <div class="contrast-heading">Config-driven multi-wilayah</div>
                <p>Skema <code>regions</code> menyimpan AOI, <code>metric_epsg</code>, zona waktu (WIB/WITA/WIT), dan parameter per daerah tanpa ubah kode inti.</p>
              </div>
            </div>
          </div>
        </div>

        <div class="evidence-strip">
          <div class="ev-item">
            <span class="ev-badge ev-e1">E1</span>
            <div><strong>Observasi Satelit</strong><br/><span>Frekuensi anomali radar Sentinel-1 (10–20&nbsp;m)</span></div>
          </div>
          <div class="ev-item">
            <span class="ev-badge ev-e2">E2</span>
            <div><strong>Laporan Kejadian</strong><br/><span>Catatan BPBD/lapangan berpresisi lokasi</span></div>
          </div>
          <div class="ev-item">
            <span class="ev-badge ev-e3">E3</span>
            <div><strong>Indikator Fisik</strong><br/><span>HAND, elevasi DEM, lereng &amp; jarak sungai</span></div>
          </div>
        </div>

        ${footerHtml(2, total)}
      </div>
    </section>
    `,

    // 03 — Overview Dashboard
    `
    <section class="slide slide-light" data-name="slide-03-overview">
      <div class="slide-inner">
        <div class="header-block compact">
          <div class="eyebrow">03 / 10 · RINGKASAN EKSEKUTIF</div>
          <h2 class="slide-title">Dashboard jujur dalam satu layar</h2>
          <p class="slide-lead">
            Status dataset, ringkasan titik rawan, estimasi paparan bangunan, dan puncak hujan 7 hari ditampilkan bersama asal data dan keterbatasannya.
          </p>
        </div>

        <div class="shot-wrap">
          ${browserFrame(imgOverview, "/overview", { maxHeight: 736 })}
        </div>

        <div class="takeaway-row cols-3">
          <div class="takeaway-card">
            <div class="tk-kicker">434 LOKASI AKTIF</div>
            <div class="tk-text">Titik terindikasi satelit (permukiman/campuran), <strong>0 terkonfirmasi</strong> karena arsip E2 belum diimpor.</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">280 BANGUNAN</div>
            <div class="tk-text">Estimasi paparan bebas hitung ganda, lengkap dengan tabel cepat <strong>5 Desa Teratas</strong>.</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">76,9 MM / 7 HARI</div>
            <div class="tk-text">Puncak akumulasi hujan sub-DAS, plus kartu jujur <strong>“Data belum tersedia”</strong> untuk kejadian.</div>
          </div>
        </div>

        ${footerHtml(3, total)}
      </div>
    </section>
    `,

    // 04 — Map 2D
    `
    <section class="slide slide-light" data-name="slide-04-map-2d">
      <div class="slide-inner">
        <div class="header-block">
          <div class="eyebrow">04 / 10 · MAP EXPLORER 2D</div>
          <h2 class="slide-title">Satu peta, tiga wilayah analisis</h2>
          <p class="slide-lead">
            Banjir tidak berhenti di garis batas administratif. Platform memadukan wilayah admin (309 desa), zona deteksi satelit, hingga seluruh DAS Citarum.
          </p>
        </div>

        <div class="shot-wrap">
          ${browserFrame(imgMap2d, "/map?layers=admin,hydro,rivers,hotspots", { maxHeight: 615 })}
        </div>

        <div class="takeaway-row cols-3">
          <div class="takeaway-card">
            <div class="tk-kicker">CAKUPAN HIDROLOGIS</div>
            <div class="tk-text">30 kecamatan &amp; 309 desa Karawang plus <strong>10 sub-DAS</strong> (hulu, waduk, hilir, &amp; DAS lokal).</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">9 GRUP LAYER</div>
            <div class="tk-text">Kontrol aktif/nonaktif, transparansi (<em>opacity</em>) per layer, legenda dinamis, &amp; status QA.</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">PENCARIAN CTRL + K</div>
            <div class="tk-text">Lompat cepat ke kecamatan, desa, atau halaman analisis tanpa berpindah konteks peta.</div>
          </div>
        </div>

        ${footerHtml(4, total)}
      </div>
    </section>
    `,

    // 05 — Map 3D
    `
    <section class="slide slide-light" data-name="slide-05-map-3d">
      <div class="slide-inner">
        <div class="header-block">
          <div class="eyebrow">05 / 10 · VISUALISASI 3D TERRAIN &amp; MVT</div>
          <h2 class="slide-title">Terrain 3D &amp; ekstrusi bangunan</h2>
          <p class="slide-lead">
            Permukaan elevasi disajikan langsung dari DEM sendiri lewat TiTiler kustom, dipadukan ekstrusi bangunan PostGIS Vector Tiles (MVT) pada zoom detail.
          </p>
        </div>

        <div class="shot-wrap">
          ${browserFrame(imgMap3d, "/map?mode=3d · KRW-HS-0013 (Kalihurip)", { maxHeight: 615 })}
        </div>

        <div class="takeaway-row cols-3">
          <div class="takeaway-card">
            <div class="tk-kicker">TERRAIN-RGB KUSTOM</div>
            <div class="tk-text">DEM GLO-30 (30 m) via TiTiler <em>allowlist</em> DB, tanpa API key peta 3D berbayar di browser.</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">BANGUNAN MVT POSTGIS</div>
            <div class="tk-text">Bangunan di poligon titik rawan disorot oranye; berlabel <strong>tinggi indikatif 4,5 m</strong> (bukan LiDAR).</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">FALLBACK OTOMATIS 2D</div>
            <div class="tk-text">Tetap nyaman di laptop instansi: turun otomatis ke mode 2D bila akselerasi WebGL lemah.</div>
          </div>
        </div>

        ${footerHtml(5, total)}
      </div>
    </section>
    `,

    // 06 — Hotspots Detail & Audit
    `
    <section class="slide slide-light" data-name="slide-06-hotspots-audit">
      <div class="slide-inner">
        <div class="header-block compact">
          <div class="eyebrow">06 / 10 · TITIK RAWAN &amp; VERIFIKASI</div>
          <h2 class="slide-title">Setiap poligon wajib bisa dijelaskan</h2>
          <p class="slide-lead">
            Tidak ada skor misterius. Setiap kandidat menampilkan kalimat alasan klasifikasi, catatan kehati-hatian otomatis, indikator E3, dan alur review analis.
          </p>
        </div>

        <div class="shot-wrap">
          ${browserFrame(imgHotspots, "/hotspots?selected=KRW-HS-0013", { maxHeight: 790 })}
        </div>

        <div class="takeaway-row cols-2">
          <div class="takeaway-card accent-amber">
            <div class="tk-kicker">FLAGS KEHATI-HATIAN OTOMATIS</div>
            <div class="tk-text">Pada <strong>KRW-HS-0013</strong> (30/201 akuisisi, 14,7%), sistem otomatis menandai <em>“Kawasan padat”</em> &amp; <em>“HAND &gt; 10 m (cek atap datar/kolam)”</em> sebelum petugas menyimpulkan genangan.</div>
          </div>
          <div class="takeaway-card accent-blue">
            <div class="tk-kicker">AUDIT TRAIL APPEND-ONLY</div>
            <div class="tk-text">Review analis (<code>confirmed</code> / <code>rejected</code>) mewajibkan alasan tercatat permanen. Laporan presisi tingkat kecamatan/kabupaten tidak otomatis menaikkan status poligon lokal.</div>
          </div>
        </div>

        ${footerHtml(6, total)}
      </div>
    </section>
    `,

    // 07 — Village Ranking
    `
    <section class="slide slide-light" data-name="slide-07-village-ranking">
      <div class="slide-inner">
        <div class="header-block">
          <div class="eyebrow">07 / 10 · PRIORITAS WILAYAH</div>
          <h2 class="slide-title">Peringkat desa transparan &amp;<br/>bebas hitung ganda</h2>
          <p class="slide-lead">
            Desa/kelurahan diurutkan langsung dari angka paparan mentah yang dapat diaudit oleh Bappeda &amp; BPBD — bukan indeks komposit tertutup.
          </p>
        </div>

        <div class="shot-wrap">
          ${browserFrame(imgRanking, "/hotspots?tab=ranking", { maxHeight: 654 })}
        </div>

        <div class="takeaway-row cols-3">
          <div class="takeaway-card">
            <div class="tk-kicker">ST_UNION EPSG:32748</div>
            <div class="tk-text">Poligon aktif per desa digabung terlebih dulu pada CRS metrik agar bangunan beririsan tidak dihitung dua kali.</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">DATA MENTAH TERBUKA</div>
            <div class="tk-text">Contoh pilot teratas: <strong>Kalihurip</strong> (47 bgn, 336 jiwa), <strong>Mulyasejati</strong> (37 bgn, 420 jiwa), <strong>Pusakajaya Utara</strong> (21 bgn).</div>
          </div>
          <div class="takeaway-card">
            <div class="tk-kicker">AKSI CEPAT “TERBANG”</div>
            <div class="tk-text">Satu klik membawa peta langsung ke desa terpilih dalam tampilan 3D untuk inspeksi tapak.</div>
          </div>
        </div>

        ${footerHtml(7, total)}
      </div>
    </section>
    `,

    // 08 — Rainfall Sub-DAS
    `
    <section class="slide slide-light" data-name="slide-08-rainfall">
      <div class="slide-inner">
        <div class="header-block compact">
          <div class="eyebrow">08 / 10 · KONTEKS HIDROLOGI</div>
          <h2 class="slide-title">Curah hujan per sub-DAS: hulu ≠ hilir</h2>
          <p class="slide-lead">
            Data harian CHIRPS V3 (126.000 baris) dihitung per sub-DAS &amp; kecamatan dengan peringatan moderasi kaskade waduk Saguling–Cirata–Jatiluhur.
          </p>
        </div>

        <div class="shot-wrap">
          ${browserFrame(imgRainfall, "/rainfall · Sub-DAS 5080009500 (1 Tahun)", { maxHeight: 760 })}
        </div>

        <div class="takeaway-row cols-2">
          <div class="takeaway-card">
            <div class="tk-kicker">AKUMULASI 3 / 7 / 30 HARI</div>
            <div class="tk-text">Arsip <code>2023-12-17 s.d. 2026-10-31 UTC</code>. Sub-DAS hilir 5080009500 mencatat total 1 tahun <strong>1.972,4 mm</strong> &amp; puncak harian <strong>74,8 mm</strong> (17 Jan 2026).</div>
          </div>
          <div class="takeaway-card accent-amber">
            <div class="tk-kicker">MODERASI WADUK CITARUM</div>
            <div class="tk-text">Ringkasan dipisah antara <strong>Hulu</strong>, <strong>Zona Waduk</strong>, <strong>Hilir &amp; Cibeet</strong>, serta <strong>DAS Lokal</strong> agar hujan hulu tidak dibaca naif sebagai banjir langsung di hilir.</div>
          </div>
        </div>

        ${footerHtml(8, total)}
      </div>
    </section>
    `,

    // 09 — Data Catalog QA & Tech Stack
    `
    <section class="slide slide-light" data-name="slide-09-catalog-stack">
      <div class="slide-inner">
        <div class="header-block compact">
          <div class="eyebrow">09 / 10 · TATA KELOLA DATA &amp; ARSITEKTUR</div>
          <h2 class="slide-title">Katalog QA otomatis &amp; stack modern</h2>
          <p class="slide-lead">
            Setiap dataset tercatat beserta CRS asli, lisensi, checksum SHA-256, visibilitas <code>internal</code>, dan hasil pemeriksaan kualitas PostGIS.
          </p>
        </div>

        <div class="shot-wrap">
          ${browserFrame(imgCatalog, "/data · 10 dataset (5 lulus QA · 5 catatan)", { maxHeight: 678 })}
        </div>

        <div class="stack-panel">
          <div class="stack-title">ARSITEKTUR &amp; TECH STACK INTI</div>
          <div class="stack-grid">
            <div class="stack-chip"><strong>Frontend</strong><span>Next.js 16 · TS · Tailwind</span></div>
            <div class="stack-chip"><strong>WebGIS</strong><span>MapLibre GL (2D/3D)</span></div>
            <div class="stack-chip"><strong>Backend API</strong><span>FastAPI · Python 3.12</span></div>
            <div class="stack-chip"><strong>Spatial DB</strong><span>PostgreSQL 17 · PostGIS 3.5</span></div>
            <div class="stack-chip"><strong>Raster Tiler</strong><span>TiTiler Kustom (Allowlist)</span></div>
            <div class="stack-chip"><strong>EO Pipeline</strong><span>Google Earth Engine + Colab</span></div>
          </div>
        </div>

        ${footerHtml(9, total)}
      </div>
    </section>
    `,

    // 10 — Roadmap & Credit
    `
    <section class="slide slide-dark" data-name="slide-10-roadmap-credit">
      ${topoSvg(0.14)}
      <div class="slide-inner roadmap-inner">
        <div class="header-block compact">
          <div class="eyebrow eyebrow-dark">
            <span class="pulse-dot"></span>
            10 / 10 · PENGEMBANGAN SELANJUTNYA
          </div>
          <h2 class="slide-title title-dark">Dari prototype menuju<br/>production-ready Pemda</h2>
          <p class="slide-lead lead-dark">
            Kode inti dibangun siap tumbuh — komponen produksi, data resmi, dan model hidraulika ditambahkan bertahap tanpa menulis ulang fondasi.
          </p>
        </div>

        <div class="roadmap-list">
          <div class="road-card">
            <div class="road-step">01</div>
            <div class="road-body">
              <div class="road-tag">TAHAP 1 · DATA RESMI &amp; VALIDASI (v1)</div>
              <h3>Penggantian dataset &amp; uji lapangan</h3>
              <p>Mengganti data publik non-resmi &amp; <strong>MERIT Hydro HAND (CC-BY-NC 4.0)</strong> dengan batas resmi <strong>BIG</strong>, DAS <strong>KLHK/BBWS</strong>, <strong>DEMNAS (±8 m)</strong> + HAND internal, arsip kejadian <strong>BPBD/BNPB (D-10)</strong>, pos hujan <strong>BMKG</strong>, serta peta LP2B/tambak.</p>
            </div>
          </div>

          <div class="road-card">
            <div class="road-step">02</div>
            <div class="road-body">
              <div class="road-tag">TAHAP 2 · OTOMASI &amp; OPERASIONAL (MVP)</div>
              <h3>Pipeline terjadwal &amp; infrastruktur VPS</h3>
              <p>Menambahkan <strong>Celery + Redis</strong>, <strong>GEE Service Account + GCS</strong> (ingest hujan harian IMERG/CHIRPS &amp; deteksi pasca-kejadian otomatis), object storage <strong>S3/MinIO</strong>, basemap self-hosted <strong>PMTiles</strong>, VPS ber-<strong>HTTPS</strong>, monitoring, &amp; uji backup/restore.</p>
            </div>
          </div>

          <div class="road-card">
            <div class="road-step">03</div>
            <div class="road-body">
              <div class="road-tag">TAHAP 3 · LANJUTAN / BERGERBANG DATA (PHASE 5)</div>
              <h3>Hidraulika 3D Tingkat C &amp; early warning</h3>
              <p>Integrasi observasi <strong>TMA sungai &amp; operasi waduk (D-11)</strong>, hasil model terkalibrasi <strong>HEC-HMS / HEC-RAS 2D</strong> (DTM/LiDAR + penampang sungai) untuk kedalaman &amp; <em>lead time</em>, serta workflow peringatan dini sesuai SOP resmi instansi.</p>
            </div>
          </div>
        </div>

        <div class="credit-card">
          <div class="credit-avatar">SHM</div>
          <div class="credit-text">
            <div class="credit-label">CREDIT · CONCEPT, ARCHITECTURE &amp; DEVELOPMENT</div>
            <div class="credit-name">${escapeHtml(AUTHOR_NAME)}</div>
            <div class="credit-cta">Terbuka untuk diskusi teknis, masukan validasi hidrologi/GIS, &amp; kolaborasi adaptasi wilayah.</div>
          </div>
        </div>

        <div class="disclaimer-box">
          <strong>Catatan Transparansi &amp; Atribusi Data:</strong> Ini adalah <strong>prototype non-komersial</strong> (bukan peta resmi BPBD/BNPB, bukan prediksi/probabilitas banjir, dan bukan sistem peringatan dini). Sumber publik pilot: ESA Copernicus Sentinel-1 &amp; DEM GLO-30, ESA WorldCover, JRC GSW, UCSB CHIRPS V3, MERIT Hydro (CC-BY-NC 4.0), HDX COD-AB, HydroSHEDS, Google Open Buildings v3, WorldPop, &amp; OpenStreetMap contributors.
        </div>

        ${footerHtml(10, total, { dark: true, showSwipe: false })}
      </div>
    </section>
    `,
  ];

  const joined = slides.join("\n");

  return `<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Flood Intelligence Platform — LinkedIn Carousel (Singgih Hamdani Ma'ruf)</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    @page {
      size: 1080px 1350px;
      margin: 0;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 1080px;
      background: #0b1f3a;
      font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
      color: #0f172a;
      -webkit-font-smoothing: antialiased;
      text-rendering: optimizeLegibility;
    }
    .slide {
      width: 1080px;
      height: 1350px;
      position: relative;
      overflow: hidden;
      page-break-after: always;
      break-after: page;
    }
    .slide:last-child {
      page-break-after: auto;
      break-after: auto;
    }
    .slide-light {
      background: linear-gradient(180deg, #f8fafc 0%, #eef3f9 100%);
    }
    .slide-dark {
      background: radial-gradient(circle at 85% 12%, #173b6c 0%, #0b1f3a 52%, #071529 100%);
      color: #f8fafc;
    }
    .topo-bg {
      position: absolute;
      inset: 0;
      width: 1080px;
      height: 1350px;
      pointer-events: none;
    }
    .slide-inner {
      position: relative;
      z-index: 1;
      width: 100%;
      height: 100%;
      padding: 46px 50px 34px 50px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 20px;
    }
    .eyebrow {
      display: inline-flex;
      align-items: center;
      gap: 9px;
      font-size: 13px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: #1d4ed8;
      background: #dbeafe;
      border: 1px solid #bfdbfe;
      padding: 6px 14px;
      border-radius: 999px;
      margin-bottom: 14px;
    }
    .eyebrow-dark {
      color: #7dd3fc;
      background: rgba(56, 189, 248, 0.12);
      border-color: rgba(125, 211, 252, 0.3);
    }
    .pulse-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: #38bdf8;
      display: inline-block;
    }
    .header-block { flex-shrink: 0; }
    .header-block.compact .slide-title { font-size: 40px; margin-bottom: 8px; }
    .header-block.compact .slide-lead { font-size: 19px; }
    .slide-title {
      font-size: 44px;
      font-weight: 800;
      line-height: 1.1;
      letter-spacing: -0.03em;
      color: #0f172a;
      margin-bottom: 12px;
    }
    .title-dark { color: #ffffff; }
    .slide-lead {
      font-size: 20.5px;
      line-height: 1.48;
      color: #475569;
      max-width: 940px;
    }
    .lead-dark { color: #cbd5e1; }

    /* Cover */
    .cover-inner { padding-top: 50px; gap: 18px; }
    .cover-title {
      font-size: 70px;
      font-weight: 800;
      line-height: 1.02;
      letter-spacing: -0.035em;
      color: #ffffff;
      margin: 4px 0 14px 0;
    }
    .cover-lead {
      font-size: 21px;
      line-height: 1.46;
      color: #cbd5e1;
      max-width: 970px;
      margin-bottom: 16px;
    }
    .cover-lead strong { color: #ffffff; font-weight: 600; }
    .chip-row { display: flex; flex-wrap: wrap; gap: 10px; }
    .chip {
      font-size: 14px;
      font-weight: 600;
      padding: 7px 14px;
      border-radius: 10px;
    }
    .chip-dark {
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid rgba(255, 255, 255, 0.16);
      color: #e2e8f0;
    }
    .chip-accent {
      background: rgba(234, 88, 12, 0.2);
      border: 1px solid rgba(251, 146, 60, 0.45);
      color: #fed7aa;
    }
    .cover-hero { flex: 1; display: flex; align-items: center; }
    .cover-metrics {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 16px;
    }
    .metric-box {
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(255, 255, 255, 0.14);
      border-radius: 16px;
      padding: 18px 20px;
    }
    .metric-val {
      font-size: 38px;
      font-weight: 800;
      letter-spacing: -0.025em;
      color: #38bdf8;
      line-height: 1.05;
      margin-bottom: 6px;
    }
    .metric-lbl {
      font-size: 14.5px;
      font-weight: 600;
      color: #f1f5f9;
      line-height: 1.35;
    }
    .metric-lbl span { font-weight: 400; color: #94a3b8; font-size: 13px; }

    /* Browser frame */
    .shot-wrap {
      flex: 1;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 0;
    }
    .browser-frame {
      width: 100%;
      border-radius: 16px;
      overflow: hidden;
      background: #ffffff;
      border: 1px solid #cbd5e1;
      box-shadow: 0 22px 50px rgba(15, 23, 42, 0.12), 0 4px 12px rgba(15, 23, 42, 0.06);
    }
    .browser-frame-dark {
      border-color: rgba(148, 163, 184, 0.35);
      box-shadow: 0 28px 70px rgba(2, 6, 23, 0.55);
    }
    .browser-bar {
      height: 30px;
      background: #f1f5f9;
      border-bottom: 1px solid #e2e8f0;
      padding: 0 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 12px;
      color: #64748b;
    }
    .browser-dots { display: flex; gap: 6px; }
    .dot { width: 9px; height: 9px; border-radius: 50%; background: #cbd5e1; }
    .browser-route {
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 11.5px;
      color: #334155;
      background: #ffffff;
      border: 1px solid #e2e8f0;
      padding: 2px 12px;
      border-radius: 999px;
    }
    .browser-tag { font-size: 11px; font-weight: 600; color: #64748b; }
    .browser-body { background: #ffffff; line-height: 0; }

    /* Takeaways */
    .takeaway-row {
      display: grid;
      gap: 14px;
      flex-shrink: 0;
    }
    .cols-3 { grid-template-columns: repeat(3, 1fr); }
    .cols-2 { grid-template-columns: repeat(2, 1fr); }
    .takeaway-card {
      background: #ffffff;
      border: 1px solid #dbe3ee;
      border-top: 3px solid #2563eb;
      border-radius: 14px;
      padding: 16px 18px;
      box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
    }
    .takeaway-card.accent-amber { border-top-color: #d97706; }
    .takeaway-card.accent-blue { border-top-color: #0284c7; }
    .tk-kicker {
      font-size: 12px;
      font-weight: 800;
      letter-spacing: 0.07em;
      color: #1e40af;
      margin-bottom: 6px;
    }
    .accent-amber .tk-kicker { color: #b45309; }
    .tk-text {
      font-size: 15px;
      line-height: 1.44;
      color: #334155;
    }
    .tk-text code {
      font-size: 13.5px;
      background: #f1f5f9;
      padding: 1px 5px;
      border-radius: 5px;
      color: #0f172a;
    }

    /* Slide 02 contrast */
    .contrast-stack {
      display: flex;
      flex-direction: column;
      gap: 24px;
      flex: 1;
      justify-content: center;
    }
    .contrast-card {
      background: #ffffff;
      border: 1px solid #dbe3ee;
      border-radius: 18px;
      padding: 28px 28px;
      display: flex;
      gap: 22px;
      align-items: center;
      box-shadow: 0 6px 18px rgba(15, 23, 42, 0.04);
    }
    .contrast-num {
      font-size: 28px;
      font-weight: 800;
      color: #2563eb;
      background: #eff6ff;
      border: 1px solid #bfdbfe;
      width: 58px;
      height: 58px;
      border-radius: 14px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .contrast-grid {
      display: grid;
      grid-template-columns: 1fr 28px 1fr;
      gap: 14px;
      align-items: center;
      flex: 1;
    }
    .contrast-arrow {
      font-size: 24px;
      font-weight: 800;
      color: #94a3b8;
      text-align: center;
    }
    .mini-label {
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.08em;
      margin-bottom: 5px;
    }
    .bad-label { color: #b91c1c; }
    .good-label { color: #047857; }
    .contrast-heading {
      font-size: 18px;
      font-weight: 700;
      color: #0f172a;
      margin-bottom: 5px;
    }
    .contrast-col p { font-size: 14.8px; line-height: 1.45; color: #475569; }
    .contrast-col code {
      font-size: 13px;
      background: #f1f5f9;
      padding: 1px 5px;
      border-radius: 4px;
    }
    .evidence-strip {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 14px;
      background: #0f172a;
      color: #f8fafc;
      border-radius: 16px;
      padding: 20px 22px;
    }
    .ev-item { display: flex; gap: 12px; align-items: flex-start; font-size: 14.5px; line-height: 1.38; }
    .ev-item span { color: #cbd5e1; font-size: 13px; }
    .ev-badge {
      font-size: 13px;
      font-weight: 800;
      padding: 5px 10px;
      border-radius: 8px;
      flex-shrink: 0;
    }
    .ev-e1 { background: #f97316; color: #ffffff; }
    .ev-e2 { background: #10b981; color: #ffffff; }
    .ev-e3 { background: #38bdf8; color: #0f172a; }

    /* Slide 09 stack */
    .stack-panel {
      background: #0f172a;
      color: #f8fafc;
      border-radius: 16px;
      padding: 18px 22px;
    }
    .stack-title {
      font-size: 11.5px;
      font-weight: 800;
      letter-spacing: 0.1em;
      color: #7dd3fc;
      margin-bottom: 12px;
    }
    .stack-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
    }
    .stack-chip {
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(255, 255, 255, 0.12);
      border-radius: 10px;
      padding: 10px 14px;
      display: flex;
      flex-direction: column;
      gap: 2px;
    }
    .stack-chip strong { font-size: 12px; color: #93c5fd; font-weight: 700; }
    .stack-chip span { font-size: 14px; color: #f8fafc; font-weight: 600; }

    /* Slide 10 roadmap */
    .roadmap-inner { gap: 18px; }
    .roadmap-list { display: flex; flex-direction: column; gap: 22px; flex: 1; justify-content: center; }
    .road-card {
      background: rgba(255, 255, 255, 0.06);
      border: 1px solid rgba(148, 163, 184, 0.22);
      border-radius: 18px;
      padding: 26px 26px;
      display: flex;
      gap: 20px;
      align-items: flex-start;
    }
    .road-step {
      font-size: 24px;
      font-weight: 800;
      color: #0b1f3a;
      background: #38bdf8;
      width: 52px;
      height: 52px;
      border-radius: 13px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    .road-tag {
      font-size: 12px;
      font-weight: 700;
      letter-spacing: 0.08em;
      color: #7dd3fc;
      margin-bottom: 4px;
    }
    .road-body h3 { font-size: 22px; font-weight: 700; color: #ffffff; margin-bottom: 6px; }
    .road-body p { font-size: 15.8px; line-height: 1.48; color: #cbd5e1; }
    .road-body strong { color: #ffffff; }

    .credit-card {
      background: linear-gradient(135deg, rgba(37, 99, 235, 0.32), rgba(14, 165, 233, 0.16));
      border: 1px solid rgba(125, 211, 252, 0.4);
      border-radius: 18px;
      padding: 20px 24px;
      display: flex;
      align-items: center;
      gap: 18px;
    }
    .credit-avatar {
      width: 64px;
      height: 64px;
      border-radius: 50%;
      background: #ffffff;
      color: #0b1f3a;
      font-size: 20px;
      font-weight: 800;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
      letter-spacing: -0.02em;
    }
    .credit-label {
      font-size: 11px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: #bae6fd;
      margin-bottom: 2px;
    }
    .credit-name { font-size: 27px; font-weight: 800; color: #ffffff; letter-spacing: -0.02em; }
    .credit-cta { font-size: 14.5px; color: #e2e8f0; margin-top: 3px; }

    .disclaimer-box {
      font-size: 12.2px;
      line-height: 1.46;
      color: #94a3b8;
      background: rgba(2, 6, 23, 0.42);
      border: 1px solid rgba(148, 163, 184, 0.18);
      border-radius: 12px;
      padding: 12px 16px;
    }
    .disclaimer-box strong { color: #cbd5e1; }

    /* Footer */
    .slide-footer {
      border-top: 1px solid #cbd5e1;
      padding-top: 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 13.5px;
      color: #475569;
      flex-shrink: 0;
    }
    .slide-footer-dark {
      border-top-color: rgba(148, 163, 184, 0.25);
      color: #cbd5e1;
    }
    .footer-left, .footer-right { display: flex; align-items: center; gap: 8px; }
    .brand-mark-sm {
      width: 10px;
      height: 10px;
      border-radius: 3px;
      background: #2563eb;
      display: inline-block;
    }
    .slide-footer-dark .brand-mark-sm { background: #38bdf8; }
    .footer-sep { opacity: 0.5; }
    .footer-page { font-weight: 700; color: #0f172a; }
    .slide-footer-dark .footer-page { color: #7dd3fc; }
  </style>
</head>
<body>
${joined}
</body>
</html>`;
}

function buildCover1200x627Html() {
  const imgMap3d = assetUrl("03-map-3d-hotspot-buildings.png");
  const imgMap2d = assetUrl("02-map-2d-karawang-citarum.png");
  return `<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 1200px;
      height: 627px;
      overflow: hidden;
      font-family: "Inter", "Segoe UI", system-ui, sans-serif;
      background: radial-gradient(circle at 80% 20%, #173b6c 0%, #0b1f3a 58%, #071529 100%);
      color: #ffffff;
    }
    .wrap {
      width: 1200px;
      height: 627px;
      padding: 46px 50px;
      display: grid;
      grid-template-columns: 500px 1fr;
      gap: 36px;
      align-items: center;
      position: relative;
    }
    .left { display: flex; flex-direction: column; justify-content: space-between; height: 100%; }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      font-size: 11.5px;
      font-weight: 700;
      letter-spacing: 0.1em;
      color: #7dd3fc;
      background: rgba(56, 189, 248, 0.14);
      border: 1px solid rgba(125, 211, 252, 0.32);
      padding: 6px 12px;
      border-radius: 999px;
      width: fit-content;
      margin-bottom: 18px;
    }
    h1 {
      font-size: 52px;
      font-weight: 800;
      line-height: 1.05;
      letter-spacing: -0.03em;
      margin-bottom: 16px;
    }
    p.sub {
      font-size: 17px;
      line-height: 1.5;
      color: #cbd5e1;
      margin-bottom: 20px;
    }
    .tags { display: flex; flex-wrap: nowrap; gap: 7px; }
    .tag {
      font-size: 11.5px;
      font-weight: 600;
      padding: 6px 10px;
      border-radius: 8px;
      white-space: nowrap;
      background: rgba(255, 255, 255, 0.08);
      border: 1px solid rgba(255, 255, 255, 0.15);
      color: #e2e8f0;
    }
    .tag.orange {
      background: rgba(234, 88, 12, 0.22);
      border-color: rgba(251, 146, 60, 0.45);
      color: #fed7aa;
    }
    .foot {
      border-top: 1px solid rgba(148, 163, 184, 0.25);
      padding-top: 14px;
    }
    .author { font-size: 16px; font-weight: 700; color: #ffffff; }
    .note { font-size: 11.5px; color: #94a3b8; margin-top: 3px; }
    .right { position: relative; height: 100%; display: flex; align-items: center; }
    .back-shot {
      position: absolute;
      right: -12px;
      top: 10px;
      width: 470px;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid rgba(148, 163, 184, 0.35);
      box-shadow: 0 20px 50px rgba(2, 6, 23, 0.5);
      opacity: 0.78;
    }
    .front-shot {
      position: relative;
      z-index: 2;
      width: 575px;
      margin-top: 90px;
      border-radius: 14px;
      overflow: hidden;
      border: 1px solid rgba(226, 232, 240, 0.45);
      box-shadow: 0 28px 65px rgba(2, 6, 23, 0.65);
      background: #ffffff;
    }
    .bar {
      height: 22px;
      background: #f1f5f9;
      border-bottom: 1px solid #e2e8f0;
      display: flex;
      align-items: center;
      padding: 0 10px;
      gap: 5px;
      font-size: 10px;
      color: #64748b;
    }
    .d { width: 7px; height: 7px; border-radius: 50%; background: #cbd5e1; }
    .bar span.r { margin-left: 8px; font-family: ui-monospace, monospace; color: #334155; }
    img { width: 100%; display: block; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="left">
      <div>
        <div class="pill">PROTOTYPE · GEOSPATIAL DSS</div>
        <h1>Flood Intelligence<br/>Platform</h1>
        <p class="sub">Pemetaan titik rawan genangan, paparan permukiman, &amp; hidrologi DAS berbasis bukti transparan (E1/E2/E3). <em>Config-driven multi-wilayah</em>.</p>
        <div class="tags">
          <span class="tag">Next.js 16</span>
          <span class="tag orange">MapLibre 3D</span>
          <span class="tag">FastAPI</span>
          <span class="tag">PostGIS</span>
          <span class="tag">TiTiler</span>
          <span class="tag">Earth Engine</span>
        </div>
      </div>
      <div class="foot">
        <div class="author">By ${escapeHtml(AUTHOR_NAME)}</div>
        <div class="note">Pilot Kab. Karawang &amp; DAS Citarum · Prototype non-komersial (bukan peta resmi)</div>
      </div>
    </div>
    <div class="right">
      <div class="back-shot">
        <div class="bar"><span class="d"></span><span class="d"></span><span class="d"></span><span class="r">/map · 2D DAS Citarum</span></div>
        <img src="${imgMap2d}" alt="2D Map" />
      </div>
      <div class="front-shot">
        <div class="bar"><span class="d"></span><span class="d"></span><span class="d"></span><span class="r">/map · 3D Terrain &amp; Buildings MVT</span></div>
        <img src="${imgMap3d}" alt="3D Map" />
      </div>
    </div>
  </div>
</body>
</html>`;
}

function buildSquarePackHtml() {
  const imgOverview = assetUrl("01-overview-dashboard.png");
  const imgMap2d = assetUrl("02-map-2d-karawang-citarum.png");
  const imgMap3d = assetUrl("03-map-3d-hotspot-buildings.png");
  const imgHotspots = assetUrl("04-hotspots-detail-audit.png");

  const cardFooter = (idx, dark = false) => `
    <div class="sq-foot ${dark ? "dark" : ""}">
      <span><strong>Flood Intelligence Platform</strong> · Prototype Non-Komersial</span>
      <span>By <strong>${escapeHtml(AUTHOR_NAME)}</strong> · 0${idx}/06</span>
    </div>
  `;

  const shotCard = (name, idx, eyebrow, title, sub, img, route, caption) => `
    <section class="sq sq-light" data-name="${name}">
      <div class="sq-in">
        <div>
          <div class="eb">${eyebrow}</div>
          <h2>${title}</h2>
          <p class="lead">${sub}</p>
        </div>
        <div class="frame">
          <div class="fbar"><span class="d"></span><span class="d"></span><span class="d"></span><span class="rt">${escapeHtml(route)}</span></div>
          <img src="${img}" alt="${escapeHtml(title)}" />
        </div>
        <div class="cap">${caption}</div>
        ${cardFooter(idx)}
      </div>
    </section>
  `;

  const cards = [
    `
    <section class="sq sq-dark" data-name="01-cover">
      <div class="sq-in">
        <div>
          <div class="eb eb-dark">PROTOTYPE · GEOSPATIAL DSS</div>
          <h1 class="sq-h1">Flood Intelligence Platform</h1>
          <p class="lead lead-dark">Pemetaan titik rawan genangan, paparan permukiman, &amp; hidrologi DAS berbasis bukti transparan (E1/E2/E3). <strong>Config-driven multi-wilayah</strong>.</p>
        </div>
        <div class="frame frame-dark">
          <div class="fbar"><span class="d"></span><span class="d"></span><span class="d"></span><span class="rt">/map · 3D Terrain &amp; Buildings MVT</span></div>
          <img src="${imgMap3d}" alt="Cover 3D" style="height: 575px; object-fit: cover; object-position: top center;" />
        </div>
        <div class="sq-chips">
          <span>Pilot: Karawang &amp; DAS Citarum</span>
          <span>1.980 kandidat S1</span>
          <span>Next.js · MapLibre · FastAPI · PostGIS</span>
        </div>
        ${cardFooter(1, true)}
      </div>
    </section>
    `,
    shotCard(
      "02-overview",
      2,
      "DASHBOARD EKSEKUTIF",
      "Ringkasan jujur &amp; real-time",
      "Menampilkan 434 titik permukiman/campuran, 280 estimasi bangunan, &amp; 5 Desa Teratas.",
      imgOverview,
      "/overview",
      "Data yang belum diimpor (arsip kejadian BPBD) ditampilkan jujur <strong>“Data belum tersedia”</strong> — tanpa angka fiktif.",
    ),
    shotCard(
      "03-map-2d",
      3,
      "MAP EXPLORER 2D",
      "309 desa &amp; 10 sub-DAS Citarum",
      "Tiga wilayah analisis (admin, deteksi satelit, &amp; hidrologis hulu–hilir) dalam 9 grup layer.",
      imgMap2d,
      "/map?layers=admin,hydro,rivers,hotspots",
      "Dilengkapi kontrol <em>opacity</em> per layer, legenda dinamis, serta pencarian cepat wilayah (<code>Ctrl + K</code>).",
    ),
    shotCard(
      "04-map-3d",
      4,
      "VISUALISASI 3D",
      "Terrain GLO-30 &amp; bangunan MVT",
      "DEM 30 m via TiTiler kustom (allowlist DB) + ekstrusi bangunan PostGIS <code>ST_AsMVT</code>.",
      imgMap3d,
      "/map?mode=3d · KRW-HS-0013",
      "Tinggi bangunan berlabel <strong>indikatif 4,5 m (bukan LiDAR)</strong> &amp; otomatis turun ke 2D bila WebGL lemah.",
    ),
    shotCard(
      "05-hotspots-audit",
      5,
      "TITIK RAWAN &amp; AUDIT",
      "Bukti E1/E2/E3 &amp; flags otomatis",
      "Memisahkan 1.546 poligon sawah dari 434 permukiman/campuran agar bebas bias irigasi.",
      imgHotspots,
      "/hotspots?selected=KRW-HS-0013",
      "Catatan review analis tersimpan <em>append-only</em>. Peringkat desa bebas hitung ganda memakai <code>ST_Union</code>.",
    ),
    `
    <section class="sq sq-dark" data-name="06-roadmap-credit">
      <div class="sq-in">
        <div>
          <div class="eb eb-dark">PENGEMBANGAN SELANJUTNYA</div>
          <h2 class="h2-dark">Menuju production-ready</h2>
          <p class="lead lead-dark">Tiga tahap pengembangan terukur setelah prototype P5 selesai:</p>
        </div>
        <div class="sq-road">
          <div class="sr"><strong>01 · Data Resmi &amp; Validasi (v1)</strong><p>Ganti data non-resmi &amp; MERIT Hydro (CC-BY-NC 4.0) dengan batas BIG, DAS KLHK/BBWS, DEMNAS (±8 m) + HAND internal, arsip BPBD (D-10), &amp; pos hujan BMKG.</p></div>
          <div class="sr"><strong>02 · Otomasi Production (MVP)</strong><p>Celery + Redis, GEE Service Account + GCS (ingest hujan harian &amp; deteksi otomatis), S3/MinIO, basemap PMTiles self-hosted, VPS HTTPS &amp; backup/restore.</p></div>
          <div class="sr"><strong>03 · Hidraulika &amp; Peringatan (Phase 5)</strong><p>TMA sungai &amp; waduk, model HEC-HMS / HEC-RAS 2D (DTM/LiDAR + penampang) untuk 3D Tingkat C (kedalaman &amp; <em>lead time</em>), serta early warning ber-SOP resmi.</p></div>
        </div>
        <div class="sq-credit">
          <div class="av">SHM</div>
          <div>
            <div class="cl">CREDIT · CONCEPT, ARCHITECTURE &amp; DEVELOPMENT</div>
            <div class="cn">${escapeHtml(AUTHOR_NAME)}</div>
            <div class="cd">Prototype non-komersial · Bukan peta resmi BPBD/BNPB. Sumber: Copernicus, WorldCover, JRC, CHIRPS, MERIT Hydro (NC), HDX, HydroSHEDS, Open Buildings, WorldPop, OSM.</div>
          </div>
        </div>
        ${cardFooter(6, true)}
      </div>
    </section>
    `,
  ];

  return `<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body { width: 1080px; font-family: "Inter", "Segoe UI", system-ui, sans-serif; background: #0b1f3a; }
    .sq { width: 1080px; height: 1080px; overflow: hidden; }
    .sq-light { background: linear-gradient(180deg, #f8fafc 0%, #eef3f9 100%); color: #0f172a; }
    .sq-dark { background: radial-gradient(circle at 85% 15%, #173b6c 0%, #0b1f3a 55%, #071529 100%); color: #ffffff; }
    .sq-in {
      width: 100%; height: 100%; padding: 40px 44px 30px;
      display: flex; flex-direction: column; justify-content: space-between; gap: 16px;
    }
    .eb {
      display: inline-block; font-size: 12px; font-weight: 700; letter-spacing: 0.1em;
      color: #1d4ed8; background: #dbeafe; border: 1px solid #bfdbfe;
      padding: 5px 12px; border-radius: 999px; margin-bottom: 10px;
    }
    .eb-dark { color: #7dd3fc; background: rgba(56,189,248,0.14); border-color: rgba(125,211,252,0.3); }
    .sq-h1 { font-size: 56px; font-weight: 800; line-height: 1.05; letter-spacing: -0.03em; margin-bottom: 10px; }
    h2 { font-size: 38px; font-weight: 800; line-height: 1.1; letter-spacing: -0.025em; margin-bottom: 8px; }
    .h2-dark { color: #ffffff; font-size: 44px; }
    .lead { font-size: 18px; line-height: 1.44; color: #475569; }
    .lead-dark { color: #cbd5e1; }
    .lead code { font-size: 15px; background: #e2e8f0; padding: 1px 5px; border-radius: 4px; }
    .frame {
      border-radius: 14px; overflow: hidden; border: 1px solid #cbd5e1; background: #ffffff;
      box-shadow: 0 18px 42px rgba(15,23,42,0.12);
    }
    .frame-dark { border-color: rgba(148,163,184,0.4); box-shadow: 0 24px 60px rgba(2,6,23,0.55); }
    .fbar {
      height: 26px; background: #f1f5f9; border-bottom: 1px solid #e2e8f0;
      display: flex; align-items: center; padding: 0 12px; gap: 5px;
    }
    .d { width: 8px; height: 8px; border-radius: 50%; background: #cbd5e1; }
    .rt { margin-left: 8px; font-family: ui-monospace, monospace; font-size: 11px; color: #334155; }
    .frame img { width: 100%; height: 615px; object-fit: cover; object-position: top center; display: block; }
    .cap {
      background: #ffffff; border: 1px solid #dbe3ee; border-left: 4px solid #2563eb;
      border-radius: 12px; padding: 14px 18px; font-size: 16px; line-height: 1.42; color: #334155;
    }
    .cap code { font-size: 14px; background: #f1f5f9; padding: 1px 5px; border-radius: 4px; }
    .sq-chips { display: flex; flex-wrap: wrap; gap: 10px; }
    .sq-chips span {
      font-size: 13.5px; font-weight: 600; padding: 8px 14px; border-radius: 10px;
      background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.16); color: #e2e8f0;
    }
    .sq-road { display: flex; flex-direction: column; gap: 20px; flex: 1; justify-content: center; }
    .sr {
      background: rgba(255,255,255,0.06); border: 1px solid rgba(148,163,184,0.24);
      border-radius: 16px; padding: 26px 26px;
    }
    .sr strong { display: block; font-size: 20px; color: #7dd3fc; margin-bottom: 8px; }
    .sr p { font-size: 17px; line-height: 1.5; color: #e2e8f0; }
    .sq-credit {
      display: flex; align-items: center; gap: 16px;
      background: linear-gradient(135deg, rgba(37,99,235,0.32), rgba(14,165,233,0.16));
      border: 1px solid rgba(125,211,252,0.4); border-radius: 16px; padding: 18px 20px;
    }
    .av {
      width: 58px; height: 58px; border-radius: 50%; background: #fff; color: #0b1f3a;
      font-size: 18px; font-weight: 800; display: flex; align-items: center; justify-content: center; flex-shrink: 0;
    }
    .cl { font-size: 10.5px; font-weight: 700; letter-spacing: 0.1em; color: #bae6fd; }
    .cn { font-size: 25px; font-weight: 800; color: #fff; }
    .cd { font-size: 11.5px; line-height: 1.4; color: #cbd5e1; margin-top: 3px; }
    .sq-foot {
      border-top: 1px solid #cbd5e1; padding-top: 12px;
      display: flex; justify-content: space-between; font-size: 13px; color: #475569;
    }
    .sq-foot.dark { border-top-color: rgba(148,163,184,0.25); color: #cbd5e1; }
  </style>
</head>
<body>
${cards.join("\n")}
</body>
</html>`;
}

async function waitImagesAndFonts(page) {
  await page.evaluate(async () => {
    await document.fonts.ready;
    await Promise.all(
      Array.from(document.images).map(
        (img) =>
          new Promise((resolve, reject) => {
            if (img.complete && img.naturalWidth > 0) {
              resolve();
            } else {
              img.addEventListener("load", resolve, { once: true });
              img.addEventListener("error", () => reject(new Error(`Failed to load ${img.src}`)), {
                once: true,
              });
            }
          }),
      ),
    );
  });
}

function assertUnderLimit(filePath, label) {
  const size = fs.statSync(filePath).size;
  if (size > MAX_LINKEDIN_IMAGE_BYTES) {
    throw new Error(`${label} exceeds LinkedIn 5 MB limit (${size} bytes)`);
  }
  console.log(`[OK] ${label} (${(size / 1024).toFixed(1)} KB)`);
}

async function main() {
  fs.mkdirSync(OUT_CAROUSEL, { recursive: true });
  fs.mkdirSync(OUT_SQUARE, { recursive: true });

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "fip-linkedin-"));
  const channel = resolveBrowserChannel();
  console.log(`Building LinkedIn kit (channel=${channel ?? "bundled-chromium"})...`);

  const browser = await chromium.launch({ channel, headless: true });
  try {
    // 1. 4:5 Carousel (1080 x 1350) + PDF
    const carouselHtmlPath = path.join(tmpDir, "carousel.html");
    fs.writeFileSync(carouselHtmlPath, buildCarouselHtml(), "utf8");
    const cPage = await browser.newPage({
      viewport: { width: 1080, height: 1350 },
      deviceScaleFactor: 1,
    });
    await cPage.goto(pathToFileURL(carouselHtmlPath).href, { waitUntil: "networkidle" });
    await waitImagesAndFonts(cPage);

    const slideLocators = cPage.locator("section.slide");
    const count = await slideLocators.count();
    for (let i = 0; i < count; i++) {
      const el = slideLocators.nth(i);
      const name = await el.getAttribute("data-name");
      const outFile = path.join(OUT_CAROUSEL, `${name}.png`);
      await el.screenshot({ path: outFile, animations: "disabled" });
      assertUnderLimit(outFile, `carousel-4x5/${name}.png`);
    }

    const pdfPath = path.join(OUT_ROOT, "LINKEDIN_CAROUSEL_1080x1350.pdf");
    await cPage.pdf({
      path: pdfPath,
      width: "1080px",
      height: "1350px",
      printBackground: true,
      preferCSSPageSize: true,
      margin: { top: 0, right: 0, bottom: 0, left: 0 },
    });
    const pdfSize = fs.statSync(pdfPath).size;
    console.log(
      `[OK] LINKEDIN_CAROUSEL_1080x1350.pdf (${(pdfSize / (1024 * 1024)).toFixed(2)} MB)`,
    );
    await cPage.close();

    // 2. 1.91:1 Cover Banner (1200 x 627)
    const coverHtmlPath = path.join(tmpDir, "cover.html");
    fs.writeFileSync(coverHtmlPath, buildCover1200x627Html(), "utf8");
    const bPage = await browser.newPage({
      viewport: { width: 1200, height: 627 },
      deviceScaleFactor: 1,
    });
    await bPage.goto(pathToFileURL(coverHtmlPath).href, { waitUntil: "networkidle" });
    await waitImagesAndFonts(bPage);
    const coverOut = path.join(OUT_ROOT, "feed-1200x627-cover.png");
    await bPage.screenshot({ path: coverOut, animations: "disabled" });
    assertUnderLimit(coverOut, "feed-1200x627-cover.png");
    await bPage.close();

    // 3. 1:1 Square Pack (1080 x 1080)
    const sqHtmlPath = path.join(tmpDir, "square.html");
    fs.writeFileSync(sqHtmlPath, buildSquarePackHtml(), "utf8");
    const sPage = await browser.newPage({
      viewport: { width: 1080, height: 1080 },
      deviceScaleFactor: 1,
    });
    await sPage.goto(pathToFileURL(sqHtmlPath).href, { waitUntil: "networkidle" });
    await waitImagesAndFonts(sPage);
    const sqLocators = sPage.locator("section.sq");
    const sqCount = await sqLocators.count();
    for (let i = 0; i < sqCount; i++) {
      const el = sqLocators.nth(i);
      const name = await el.getAttribute("data-name");
      const outFile = path.join(OUT_SQUARE, `${name}.png`);
      await el.screenshot({ path: outFile, animations: "disabled" });
      assertUnderLimit(outFile, `feed-1080x1080/${name}.png`);
    }
    await sPage.close();
  } finally {
    await browser.close();
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error("[FATAL]", err);
  process.exit(1);
});
