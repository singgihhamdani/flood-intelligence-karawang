/**
 * Generates an executive, print-first A4 Product Knowledge HTML and PDF for
 * Pemerintah Daerah (Pemda) proposals:
 *   - docs/product-knowledge/PRODUCT_KNOWLEDGE_PEMDA.html
 *   - docs/product-knowledge/PRODUCT_KNOWLEDGE_PEMDA.pdf
 *
 * Reuses the 6 live high-resolution screenshots already embedded in
 * `docs/portfolio/flood-intelligence-karawang-portfolio.html` and renders the
 * PDF cleanly with Playwright Chromium (`@playwright/test`).
 *
 * Usage:
 *   node apps/web/scripts/build-product-knowledge-pdf.mjs
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "..", "..");
const PORTFOLIO_HTML = path.join(
  REPO_ROOT,
  "docs",
  "portfolio",
  "flood-intelligence-karawang-portfolio.html",
);
const OUT_DIR = path.join(REPO_ROOT, "docs", "product-knowledge");
const OUT_HTML = path.join(OUT_DIR, "PRODUCT_KNOWLEDGE_PEMDA.html");
const OUT_PDF = path.join(OUT_DIR, "PRODUCT_KNOWLEDGE_PEMDA.pdf");

function resolveChannel() {
  if (fs.existsSync(chromium.executablePath())) return undefined;
  if (process.platform === "win32") {
    if (fs.existsSync("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe")) return "chrome";
    if (fs.existsSync("C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe")) return "msedge";
  }
  return undefined;
}

function loadLiveShots() {
  if (!fs.existsSync(PORTFOLIO_HTML)) {
    throw new Error(`Portfolio HTML tidak ditemukan: ${PORTFOLIO_HTML}`);
  }
  const html = fs.readFileSync(PORTFOLIO_HTML, "utf-8");
  const m =
    html.match(/const SHOTS = Object\.assign\(\s*\{[\s\S]*?\},\s*(\{[\s\S]*?\})\s*\);/) ||
    html.match(/const SHOTS = (\{[\s\S]*?\});/);
  if (!m) {
    throw new Error("Objek SHOTS tidak ditemukan di portfolio HTML.");
  }
  const parsed = JSON.parse(m[1]);
  if (!parsed.scenarios) {
    const heroMatch = html.match(/id="heroImg"[\s\S]*?src="(data:image\/jpeg;base64,[^"]+)"/);
    if (heroMatch) parsed.scenarios = heroMatch[1];
  }
  const required = ["overview", "scenarios", "map", "rainfall", "ranking", "catalog"];
  for (const k of required) {
    if (!parsed[k]) throw new Error(`Screenshot '${k}' tidak ditemukan.`);
  }
  return parsed;
}

function buildHtml(shots) {
  return `<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Product Knowledge: Flood Intelligence Platform untuk Pemerintah Daerah</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    @page {
      size: A4 portrait;
      margin: 0;
    }

    :root {
      --ink: #0f172a;
      --ink-2: #334155;
      --muted: #475569;
      --hairline: #e2e8f0;
      --border: #cbd5e1;
      --subtle: #f8fafc;
      --tint: #f1f5f9;
      --accent: #1d4ed8;
      --accent-soft: #eff6ff;
      --teal: #0f766e;
      --teal-soft: #f0fdfa;
      --emerald-bg: #ecfdf5;
      --emerald-ink: #065f46;
      --amber-bg: #fffbeb;
      --amber-ink: #92400e;
    }

    *, *::before, *::after { box-sizing: border-box; }
    html, body {
      margin: 0;
      padding: 0;
      background: #e2e8f0;
      color: var(--ink);
      font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 9.4pt;
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
      font-variant-numeric: tabular-nums;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }

    /* Screen preview toolbar (hidden in PDF) */
    .screen-bar {
      position: sticky;
      top: 0;
      z-index: 50;
      background: #0f172a;
      color: #ffffff;
      padding: 10px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 13px;
    }
    .screen-bar button {
      background: var(--accent);
      color: #ffffff;
      border: 0;
      border-radius: 6px;
      padding: 8px 14px;
      font-family: inherit;
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
    }

    /* Fixed A4 Page Canvas */
    .sheet {
      width: 210mm;
      height: 297mm;
      margin: 14px auto;
      background: #ffffff;
      position: relative;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      box-shadow: 0 12px 32px rgba(15, 23, 42, 0.16);
      page-break-after: always;
      break-after: page;
    }
    .sheet:last-of-type {
      page-break-after: auto;
      break-after: auto;
    }

    @media print {
      html, body { background: #ffffff; }
      .screen-bar { display: none !important; }
      .sheet {
        margin: 0;
        box-shadow: none;
        width: 210mm;
        height: 297mm;
      }
    }

    /* Cover Page (Page 1) */
    .cover-top {
      background: #0f172a;
      color: #ffffff;
      padding: 18mm 18mm 14mm;
    }
    .cover-kicker {
      font-family: "JetBrains Mono", monospace;
      font-size: 8.5pt;
      font-weight: 600;
      color: #93c5fd;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      margin-bottom: 10px;
    }
    .cover-top h1 {
      margin: 0 0 10px;
      font-size: 25pt;
      line-height: 1.15;
      letter-spacing: -0.025em;
      font-weight: 800;
      color: #ffffff;
    }
    .cover-top .lead {
      margin: 0;
      font-size: 10.8pt;
      line-height: 1.55;
      color: #cbd5e1;
      max-width: 162mm;
    }

    .cover-body {
      padding: 11mm 18mm 12mm;
      flex: 1;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
    }
    .cover-shot {
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
      background: #ffffff;
      box-shadow: 0 10px 24px -14px rgba(15, 23, 42, 0.25);
    }
    .cover-shot img {
      display: block;
      width: 100%;
      height: auto;
      aspect-ratio: 1440 / 860;
      object-fit: cover;
    }
    .cover-caption {
      margin-top: 6px;
      font-size: 8.2pt;
      color: var(--muted);
    }

    .cover-stats {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
      padding: 12px 0;
      border-top: 1px solid var(--hairline);
      border-bottom: 1px solid var(--hairline);
    }
    .stat-num {
      font-size: 14pt;
      font-weight: 800;
      color: var(--ink);
      letter-spacing: -0.02em;
      line-height: 1.15;
    }
    .stat-lbl {
      font-size: 8pt;
      font-weight: 600;
      color: var(--ink-2);
      margin-top: 2px;
    }
    .stat-sub {
      font-size: 7.3pt;
      color: var(--muted);
      margin-top: 1px;
    }

    .cover-meta-grid {
      display: grid;
      grid-template-columns: 1.25fr 1fr;
      gap: 16px;
      background: var(--subtle);
      border-radius: 8px;
      padding: 12px 14px;
      font-size: 8.3pt;
    }
    .cover-meta-grid dt {
      font-size: 7.4pt;
      font-weight: 700;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.03em;
    }
    .cover-meta-grid dd {
      margin: 2px 0 8px;
      color: var(--ink);
      font-weight: 500;
    }
    .cover-meta-grid dd:last-child { margin-bottom: 0; }

    /* Content Pages (Pages 2-8) */
    .page-header {
      padding: 10mm 16mm 4mm;
      border-bottom: 1px solid var(--hairline);
      display: flex;
      align-items: baseline;
      justify-content: space-between;
      font-size: 7.8pt;
      color: var(--muted);
    }
    .page-header strong {
      color: var(--ink);
      font-weight: 700;
    }
    .page-content {
      padding: 7mm 16mm 6mm;
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 13px;
    }
    .page-footer {
      padding: 3.5mm 16mm 8mm;
      border-top: 1px solid var(--hairline);
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 7.6pt;
      color: var(--muted);
    }
    .page-num {
      font-family: "JetBrains Mono", monospace;
      font-weight: 600;
      color: var(--ink-2);
    }

    /* Typography */
    .sec-kicker {
      font-family: "JetBrains Mono", monospace;
      font-size: 8pt;
      font-weight: 600;
      color: var(--accent);
      margin-bottom: 3px;
    }
    h2.sec-title {
      margin: 0 0 5px;
      font-size: 16pt;
      line-height: 1.2;
      letter-spacing: -0.02em;
      font-weight: 800;
      color: var(--ink);
    }
    .sec-lead {
      margin: 0;
      font-size: 9.2pt;
      color: var(--ink-2);
      line-height: 1.5;
    }
    h3.sub-title {
      margin: 0 0 6px;
      font-size: 10.6pt;
      font-weight: 700;
      color: var(--ink);
    }
    p { margin: 0 0 6px; }
    p:last-child { margin-bottom: 0; }

    /* Grids & Tables */
    .two-col {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 16px;
      align-items: start;
    }
    .three-col {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 12px;
      align-items: start;
    }
    .soft-panel {
      background: var(--subtle);
      border-radius: 8px;
      padding: 11px 13px;
    }
    .clean-list {
      margin: 0;
      padding-left: 15px;
      font-size: 8.8pt;
      color: var(--ink-2);
    }
    .clean-list li {
      margin-bottom: 5px;
    }
    .clean-list li:last-child { margin-bottom: 0; }
    .clean-list strong { color: var(--ink); }

    table.doc-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 8.2pt;
      line-height: 1.42;
    }
    table.doc-table th {
      background: var(--tint);
      color: var(--ink);
      font-weight: 700;
      text-align: left;
      padding: 6.5px 8px;
      border-bottom: 1.5px solid var(--border);
    }
    table.doc-table td {
      padding: 6.5px 8px;
      border-bottom: 1px solid var(--hairline);
      vertical-align: top;
      color: var(--ink-2);
    }
    table.doc-table tr:last-child td { border-bottom: 0; }
    table.doc-table td:first-child {
      font-weight: 600;
      color: var(--ink);
    }
    table.doc-table.compact th,
    table.doc-table.compact td {
      padding: 5px 7px;
      font-size: 7.95pt;
      line-height: 1.38;
    }

    .badge {
      display: inline-block;
      padding: 2px 7px;
      border-radius: 4px;
      font-size: 7.4pt;
      font-weight: 600;
      white-space: nowrap;
    }
    .badge-ok { background: var(--emerald-bg); color: var(--emerald-ink); }
    .badge-warn { background: var(--amber-bg); color: var(--amber-ink); }
    .badge-info { background: var(--accent-soft); color: var(--accent); }

    /* Module Showcase Blocks (2 modules per page) */
    .module-block {
      display: grid;
      grid-template-columns: 1.24fr 0.96fr;
      gap: 14px;
      align-items: start;
      padding-top: 10px;
      border-top: 1px solid var(--hairline);
    }
    .module-block:first-of-type {
      border-top: 0;
      padding-top: 0;
    }
    .mod-shot {
      border: 1px solid var(--border);
      border-radius: 7px;
      overflow: hidden;
      background: #ffffff;
    }
    .mod-shot img {
      display: block;
      width: 100%;
      height: auto;
      aspect-ratio: 1440 / 860;
      object-fit: cover;
    }
    .mod-cap {
      margin-top: 4px;
      font-size: 7.4pt;
      color: var(--muted);
    }
    .mod-tag {
      font-family: "JetBrains Mono", monospace;
      font-size: 7.5pt;
      font-weight: 600;
      color: var(--accent);
      margin-bottom: 3px;
    }
    .mod-title {
      margin: 0 0 6px;
      font-size: 11.2pt;
      line-height: 1.25;
      font-weight: 800;
      color: var(--ink);
    }
    .mod-desc {
      margin: 0 0 7px;
      font-size: 8.4pt;
      color: var(--ink-2);
      line-height: 1.46;
    }
    .mod-bullets {
      margin: 0;
      padding-left: 14px;
      font-size: 8.1pt;
      color: var(--ink-2);
      line-height: 1.44;
    }
    .mod-bullets li { margin-bottom: 4px; }
    .mod-bullets li:last-child { margin-bottom: 0; }

    /* Architecture SVG Container */
    .arch-box {
      background: var(--subtle);
      border: 1px solid var(--hairline);
      border-radius: 8px;
      padding: 10px 12px;
    }

    /* Callout Notice (calm borderless tint, no left stripe) */
    .note-box {
      background: var(--amber-bg);
      color: var(--amber-ink);
      border-radius: 7px;
      padding: 9px 12px;
      font-size: 8.2pt;
      line-height: 1.46;
    }
    .note-box strong { color: #78350f; }

    .cta-box {
      background: #0f172a;
      color: #ffffff;
      border-radius: 8px;
      padding: 13px 16px;
      display: grid;
      grid-template-columns: 1.35fr 0.85fr;
      gap: 16px;
      align-items: center;
    }
    .cta-box h3 {
      margin: 0 0 5px;
      font-size: 11.5pt;
      font-weight: 800;
      color: #ffffff;
    }
    .cta-box p {
      margin: 0;
      font-size: 8.4pt;
      color: #cbd5e1;
      line-height: 1.48;
    }
    .cta-contact {
      background: rgba(255, 255, 255, 0.08);
      border-radius: 6px;
      padding: 10px 12px;
      font-size: 8.3pt;
      line-height: 1.55;
    }
    .cta-contact strong {
      display: block;
      font-size: 9.5pt;
      color: #ffffff;
      margin-bottom: 2px;
    }
    .cta-email {
      font-family: "JetBrains Mono", monospace;
      font-size: 8pt;
      color: #93c5fd;
    }
  </style>
</head>
<body>
  <div class="screen-bar">
    <span><strong>Product Knowledge Pemda (A4)</strong> · Flood Intelligence Platform v2.4</span>
    <button type="button" onclick="window.print()">Cetak / Simpan PDF (A4)</button>
  </div>

  <!-- ==================== HALAMAN 1: SAMPUL EKSEKUTIF ==================== -->
  <section class="sheet">
    <div class="cover-top">
      <div class="cover-kicker">Product Knowledge &amp; Penawaran Teknis Pemerintah Daerah</div>
      <h1>Flood Intelligence Platform untuk Pemerintah Daerah</h1>
      <p class="lead">
        Sistem pendukung keputusan geospasial berbasis bukti terukur untuk pemetaan kerawanan genangan, simulasi hidrodinamika 2D/3D, prakiraan cuaca hulu hingga hilir, dan verifikasi aset fasilitas daerah. Dirancang multi-wilayah dan siap dipasang mandiri di infrastruktur Diskominfo.
      </p>
    </div>

    <div class="cover-body">
      <div>
        <div class="cover-shot">
          <img src="${shots.scenarios}" alt="Tampilan Simulasi Hidrodinamika 2D/3D Deltares SFINCS Kabupaten Karawang" />
        </div>
        <div class="cover-caption">
          Tangkapan layar aktual dari instans aplikasi aktif: Simulasi Hidrodinamika 2D/3D Deltares SFINCS (DEMNAS Resmi BIG 8 m + SCS Curve Number USDA) lengkap dengan komparasi dampak alih fungsi lahan RTRW 2025 (+976 ha genangan dalam pada 65 desa).
        </div>
      </div>

      <div class="cover-stats">
        <div>
          <div class="stat-num">309 desa</div>
          <div class="stat-lbl">Cakupan Pilot Resmi</div>
          <div class="stat-sub">5.674 segmen sungai utuh</div>
        </div>
        <div>
          <div class="stat-num">8 m BIG</div>
          <div class="stat-lbl">DEMNAS + HAND Internal</div>
          <div class="stat-sub">10/10 NLP · Lolos Sunset Gate</div>
        </div>
        <div>
          <div class="stat-num">+976 ha</div>
          <div class="stat-lbl">Dampak RTRW (&gt;0,50 m)</div>
          <div class="stat-sub">SFINCS SCS-CN · 65 desa naik</div>
        </div>
        <div>
          <div class="stat-num">7.202 ha</div>
          <div class="stat-lbl">Sempadan Sungai RTRW</div>
          <div class="stat-sub">1.296 poligon resmi K09B</div>
        </div>
      </div>

      <div class="cover-meta-grid">
        <dl style="margin:0;">
          <dt>Target Perangkat Daerah (OPD)</dt>
          <dd>BPBD, Bappeda, Dinas PUPR / SDA, Dinas Pertanian, Dinkes, Disdik, dan Diskominfo (Walidata Satu Data)</dd>
          <dt>Studi Kasus Pilot Berjalan</dt>
          <dd>Pemerintah Kabupaten Karawang &amp; DAS Citarum (16/16 dataset aktif: DEMNAS BIG 8 m, Tanah USDA SCS-CN, Sempadan K09B, BPBD, &amp; SFINCS 2D)</dd>
        </dl>
        <dl style="margin:0;">
          <dt>Versi Dokumen &amp; Tanggal</dt>
          <dd>Versi 2.4 · 31 Desember 2026</dd>
          <dt>Penyusun &amp; Kontak Demo</dt>
          <dd>Singgih Hamdani<br />singgihhamdani4@gmail.com</dd>
        </dl>
      </div>
    </div>
  </section>

  <!-- ==================== HALAMAN 2: RINGKASAN EKSEKUTIF & MANFAAT OPD ==================== -->
  <section class="sheet">
    <div class="page-header">
      <strong>Flood Intelligence Platform untuk Pemerintah Daerah</strong>
      <span>Product Knowledge v2.4</span>
    </div>

    <div class="page-content">
      <div>
        <div class="sec-kicker">01 · Ringkasan Eksekutif</div>
        <h2 class="sec-title">Mengubah data kebencanaan yang tersebar menjadi dasar keputusan lintas OPD</h2>
        <p class="sec-lead">
          Pengelolaan banjir di daerah sering terhambat oleh tiga masalah operasional: data spasial tersebar di berbagai dinas tanpa rujukan seragam, peta satelit otomatis salah menandai sawah/tambak sekaligus melewatkan banjir di perumahan padat, serta banyak aplikasi menyajikan skor risiko tertutup tanpa kejelasan sumber data.
        </p>
      </div>

      <div class="two-col">
        <div class="soft-panel">
          <h3 class="sub-title">Empat Prinsip Utama Platform</h3>
          <ul class="clean-list">
            <li><strong>Bukti Terpisah yang Dapat Diaudit (E1 + E2 + E3):</strong> Deteksi radar satelit (E1), laporan resmi BPBD (E2), dan konteks topografi serta Sempadan Sungai RTRW (E3) ditampilkan terpisah tanpa disembunyikan di balik indeks komposit.</li>
            <li><strong>Bebas Bias Sawah &amp; Hitung Ganda:</strong> Sawah irigasi KP2B dan tambak pesisir dipisahkan secara default dari prioritas permukiman; paparan bangunan dihitung memakai operasi union spasial pada sistem koordinat metrik UTM daerah.</li>
            <li><strong>Kejujuran Status Data (Truthful UI):</strong> Data resmi instansi, estimasi satelit, dan simulasi yang belum terkalibrasi diberi label eksplisit sampai level constraint database.</li>
            <li><strong>Pelindungan Kerja Lapangan (Manual Override):</strong> Hasil verifikasi dan koreksi koordinat petugas OPD tidak pernah tertimpa saat pembaruan atau impor ulang dataset resmi.</li>
          </ul>
        </div>

        <div class="soft-panel">
          <h3 class="sub-title">Mengapa Relevan untuk Tata Kelola Pemda</h3>
          <ul class="clean-list">
            <li><strong>Satu Mesin, Banyak Daerah (Config-Driven):</strong> Konfigurasi wilayah, CRS UTM setempat, zona waktu WIB/WITA/WIT, dan tipologi banjir (fluvial, pluvial, rob) dapat disesuaikan untuk kabupaten, kota, maupun provinsi.</li>
            <li><strong>Siap Dipasang On-Premise di Server Diskominfo:</strong> Berjalan pada 3 container Docker ringan (PostgreSQL/PostGIS, FastAPI, TiTiler) plus web Next.js tanpa ketergantungan kunci API peta berbayar.</li>
            <li><strong>Mendukung Ekosistem Satu Data Indonesia:</strong> Setiap impor data melewati verifikasi CRS, validasi geometri, checksum SHA-256, dan pencatatan log audit permanen.</li>
            <li><strong>Terbuka terhadap Model Resmi BBWS:</strong> Modul simulasi 2D bersifat engine-agnostic; mendukung otomasi Deltares SFINCS sekaligus impor GeoTIFF HEC-RAS 2D resmi.</li>
          </ul>
        </div>
      </div>

      <div>
        <h3 class="sub-title">Manfaat Langsung per Perangkat Daerah (OPD)</h3>
        <table class="doc-table">
          <thead>
            <tr>
              <th style="width:21%;">Perangkat Daerah</th>
              <th style="width:37%;">Kebutuhan Operasional Utama</th>
              <th style="width:42%;">Modul &amp; Keluaran Platform</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>BPBD Daerah</td>
              <td>Memverifikasi laporan banjir, meninjau kronologi kejadian antar-musim, dan memetakan faskes/pengungsian terdampak.</td>
              <td>Replay Historis di Peta (FR-17 Tingkat B), CRUD &amp; Verifikasi Kejadian Banjir (/flood-history), Daftar Titik Rawan, dan Peta 3D.</td>
            </tr>
            <tr>
              <td>Bappeda</td>
              <td>Menentukan prioritas program dan anggaran desa berbasis angka paparan mentah yang dapat dipertanggungjawabkan dalam musrenbang.</td>
              <td>Peringkat Desa Transparan E1+E2 (menangkap desa titik buta permukiman padat), Ringkasan Eksekutif, dan ekspor CSV/GeoJSON.</td>
            </tr>
            <tr>
              <td>Dinas PUPR / SDA</td>
              <td>Mengevaluasi titik genangan terhadap zona Sempadan Sungai RTRW, elevasi bare-earth, jaringan saluran, dan beban hujan sub-DAS.</td>
              <td>Layer Sempadan Sungai RTRW 2025 (K09B), Simulasi Hidrodinamika 2D/3D (/scenarios), Jaringan Sungai 6.004 km, dan Arsip Hujan 10 Tahun.</td>
            </tr>
            <tr>
              <td>Dinkes &amp; Disdik</td>
              <td>Memutakhirkan titik koordinat RS, Puskesmas, Klinik, dan Sekolah yang berada di wilayah rawan banjir secara bertahap.</td>
              <td>Antrean Verifikasi Fasilitas (/facilities) satuan dan massal, geser pin langsung di peta, dengan pelindungan manual_override.</td>
            </tr>
            <tr>
              <td>Diskominfo / Walidata Satu Data</td>
              <td>Menjamin keamanan data internal daerah, kontrol hak akses antar-OPD, keterlacakan versi data, dan kepatuhan lisensi.</td>
              <td>Katalog Data &amp; QA Otomatis (SHA-256, visibility=internal), Manajemen Akun RBAC 4 Peran, dan Audit Log permanen (/admin).</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div class="page-footer">
      <span>Dokumen Penawaran &amp; Product Knowledge · Flood Intelligence Platform</span>
      <span class="page-num">Halaman 2 / 8</span>
    </div>
  </section>

  <!-- ==================== HALAMAN 3: ARSITEKTUR & ADAPTASI MULTI-WILAYAH ==================== -->
  <section class="sheet">
    <div class="page-header">
      <strong>Flood Intelligence Platform untuk Pemerintah Daerah</strong>
      <span>Arsitektur &amp; Adaptasi Wilayah</span>
    </div>

    <div class="page-content">
      <div>
        <div class="sec-kicker">02 · Arsitektur Teknis &amp; Adaptasi Wilayah</div>
        <h2 class="sec-title">Alur data terpadu dari instansi, satelit, dan solver 2D hingga portal OPD</h2>
        <p class="sec-lead">
          Seluruh lapisan data diproses secara terukur dengan pemisahan ketat antara data resmi instansi dan sumber publik, disajikan melalui satu portal web yang aman pada jaringan internal Pemda.
        </p>
      </div>

      <div class="arch-box">
        <svg viewBox="0 0 700 176" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Diagram arsitektur Flood Intelligence Platform">
          <defs>
            <marker id="arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#475569" />
            </marker>
          </defs>
          <!-- Box 1 -->
          <rect x="6" y="10" width="154" height="156" rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2" />
          <text x="16" y="29" font-family="JetBrains Mono, monospace" font-size="9" font-weight="600" fill="#1d4ed8">01 · SUMBER DATA</text>
          <text x="16" y="47" font-family="Plus Jakarta Sans, sans-serif" font-size="9.5" font-weight="700" fill="#0f172a">Resmi Pemda &amp; Instansi</text>
          <text x="16" y="61" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Batas Desa &amp; RTRW (K09B)</text>
          <text x="16" y="74" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Sungai RBI, BPBD, BMKG</text>
          <text x="16" y="87" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· DEMNAS BIG 8 m (10 NLP)</text>
          <line x1="16" y1="98" x2="150" y2="98" stroke="#e2e8f0" />
          <text x="16" y="114" font-family="Plus Jakarta Sans, sans-serif" font-size="9.5" font-weight="700" fill="#0f172a">Satelit &amp; Global</text>
          <text x="16" y="128" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Sentinel-1 Dual-Pol 10 m</text>
          <text x="16" y="141" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· CHIRPS 2017+, Open-Meteo</text>
          <text x="16" y="154" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Open Buildings, WorldPop</text>

          <line x1="162" y1="88" x2="184" y2="88" stroke="#475569" stroke-width="1.5" marker-end="url(#arrow)" />

          <!-- Box 2 -->
          <rect x="188" y="10" width="154" height="156" rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2" />
          <text x="198" y="29" font-family="JetBrains Mono, monospace" font-size="9" font-weight="600" fill="#1d4ed8">02 · PEMROSESAN</text>
          <text x="198" y="47" font-family="Plus Jakarta Sans, sans-serif" font-size="9.5" font-weight="700" fill="#0f172a">Analisis &amp; Solver 2D</text>
          <text x="198" y="63" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Kalibrasi SAR 10 m (GEE)</text>
          <text x="198" y="77" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Masking Sawah &amp; Tambak</text>
          <text x="198" y="91" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Irisan Sempadan K09B</text>
          <text x="198" y="105" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Deltares SFINCS v2.5.0</text>
          <text x="198" y="119" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Impor HEC-RAS 2D Resmi</text>
          <text x="198" y="138" font-family="JetBrains Mono, monospace" font-size="7.6" fill="#0f766e">EPSG:32748 · EGM2008</text>
          <text x="198" y="152" font-family="JetBrains Mono, monospace" font-size="7.6" fill="#0f766e">Float32 COG + QA SHA-256</text>

          <line x1="344" y1="88" x2="366" y2="88" stroke="#475569" stroke-width="1.5" marker-end="url(#arrow)" />

          <!-- Box 3 -->
          <rect x="370" y="10" width="152" height="156" rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2" />
          <text x="380" y="29" font-family="JetBrains Mono, monospace" font-size="9" font-weight="600" fill="#1d4ed8">03 · INFRASTRUKTUR</text>
          <text x="380" y="47" font-family="Plus Jakarta Sans, sans-serif" font-size="9.5" font-weight="700" fill="#0f172a">3 Container Docker</text>
          <text x="380" y="64" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· PostgreSQL 17 + PostGIS</text>
          <text x="380" y="78" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· FastAPI REST &amp; CLI Impor</text>
          <text x="380" y="92" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· TiTiler Allowlist UUID</text>
          <text x="380" y="106" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· Proxy Cuaca Cache 15 mnt</text>
          <text x="380" y="120" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#334155">· RBAC + CSRF + Audit Log</text>
          <text x="380" y="142" font-family="JetBrains Mono, monospace" font-size="7.6" fill="#475569">On-Premise Diskominfo</text>
          <text x="380" y="155" font-family="JetBrains Mono, monospace" font-size="7.6" fill="#475569">Tanpa API Key Peta Berbayar</text>

          <line x1="524" y1="88" x2="546" y2="88" stroke="#475569" stroke-width="1.5" marker-end="url(#arrow)" />

          <!-- Box 4 -->
          <rect x="550" y="10" width="144" height="156" rx="8" fill="#eff6ff" stroke="#1d4ed8" stroke-width="1.3" />
          <text x="560" y="29" font-family="JetBrains Mono, monospace" font-size="9" font-weight="600" fill="#1d4ed8">04 · PORTAL OPD</text>
          <text x="560" y="47" font-family="Plus Jakarta Sans, sans-serif" font-size="9.5" font-weight="700" fill="#0f172a">Web Next.js + MapLibre</text>
          <text x="560" y="64" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#1e293b">· Dashboard Eksekutif</text>
          <text x="560" y="78" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#1e293b">· Peta 2D/3D &amp; Replay</text>
          <text x="560" y="92" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#1e293b">· Simulasi 2D/3D SFINCS</text>
          <text x="560" y="106" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#1e293b">· Cuaca 7 Hari &amp; Hujan</text>
          <text x="560" y="120" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#1e293b">· Peringkat Desa E1+E2</text>
          <text x="560" y="134" font-family="Plus Jakarta Sans, sans-serif" font-size="8.2" fill="#1e293b">· Verifikasi &amp; Ekspor CSV</text>
          <text x="560" y="152" font-family="JetBrains Mono, monospace" font-size="7.6" fill="#1d4ed8">Desktop &amp; Ponsel</text>
        </svg>
      </div>

      <div>
        <h3 class="sub-title">Adaptasi Konfigurasi untuk Beragam Karakteristik Daerah di Indonesia</h3>
        <table class="doc-table">
          <thead>
            <tr>
              <th style="width:19%;">Parameter</th>
              <th style="width:30%;">Kabupaten Agraris &amp; Industri (Pilot: Karawang)</th>
              <th style="width:27%;">Kota Pesisir / Metropolitan (Mis. Semarang / Makassar)</th>
              <th style="width:24%;">Wilayah Hulu / Cekungan Sungai</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Tipologi Banjir</td>
              <td>Luapan sungai (Citarum-Cibeet + backwater Karangligar), hujan perkotaan, dan rob pesisir (compound flooding).</td>
              <td>Genangan drainase kota, pasang surut rob, dan luapan saluran utama.</td>
              <td>Banjir bandang cepat dan genangan cekungan lembah sungai.</td>
            </tr>
            <tr>
              <td>Hierarki &amp; CRS</td>
              <td>30 Kecamatan, 309 Desa · UTM 48S (EPSG:32748), EGM2008, WIB.</td>
              <td>Kecamatan &amp; Kelurahan · Zona UTM setempat, EGM2008, WIB/WITA.</td>
              <td>Kecamatan &amp; Desa · Zona UTM setempat, EGM2008.</td>
            </tr>
            <tr>
              <td>Mitigasi Bias SAR</td>
              <td>Pemisahan sawah KP2B (91.456 ha), tambak (8.217 ha), dan fusi BPBD untuk 57 desa titik buta permukiman.</td>
              <td>Penanda kawasan padat bangunan (double-bounce) dan area pelabuhan/mangrove.</td>
              <td>Penanda lereng curam (radar shadow) dan cekungan lembah.</td>
            </tr>
            <tr>
              <td>Mitra Instansi</td>
              <td>BPBD, Bappeda, DPUPR, Dinkes/Disdik, BBWS Citarum, PJT II, BMKG.</td>
              <td>BPBD Kota, Dinas PU/SDA, Bappeda, BMKG, pengelola pelabuhan.</td>
              <td>BPBD, BPDAS/KLHK, Dinas PUPR, BMKG.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="soft-panel">
        <h3 class="sub-title">Status Kesiapan Teknis yang Sudah Teruji pada Pilot Karawang</h3>
        <div class="three-col" style="font-size:8.3pt;color:var(--ink-2);">
          <div><strong>Backend &amp; Geoprocessing:</strong> 109 tes unit pytest lulus 100%, linting ruff bersih, validasi tipe mypy strict 0 error, serta impor CLI idempoten.</div>
          <div><strong>Frontend &amp; Peta Web:</strong> 17 halaman Next.js terkompilasi bersih, 43 tes Vitest lulus, peta MapLibre 2D/3D responsif desktop dan ponsel.</div>
          <div><strong>Model Fisika &amp; Alih Fungsi Lahan:</strong> Deltares SFINCS v2.5.0 memakai infiltrasi SCS Curve Number (tanah USDA) stabil (dt 5,844 dtk) pada 2 skenario pembanding.</div>
        </div>
      </div>
    </div>

    <div class="page-footer">
      <span>Dokumen Penawaran &amp; Product Knowledge · Flood Intelligence Platform</span>
      <span class="page-num">Halaman 3 / 8</span>
    </div>
  </section>

  <!-- ==================== HALAMAN 4: TUR MODUL 1 & 2 ==================== -->
  <section class="sheet">
    <div class="page-header">
      <strong>Flood Intelligence Platform untuk Pemerintah Daerah</strong>
      <span>Tur Modul Aplikasi (1/3)</span>
    </div>

    <div class="page-content">
      <div>
        <div class="sec-kicker">03 · Tur Fitur Aplikasi Nyata (Bagian 1 dari 3)</div>
        <h2 class="sec-title">Ringkasan Eksekutif Pimpinan &amp; Peta Terpadu 2D/3D</h2>
        <p class="sec-lead">
          Seluruh tangkapan layar berikut diambil langsung dari instans aplikasi aktif Kabupaten Karawang tanpa rekayasa mockup.
        </p>
      </div>

      <article class="module-block">
        <div>
          <div class="mod-shot">
            <img src="${shots.overview}" alt="Dashboard Ringkasan Eksekutif Kabupaten Karawang" />
          </div>
          <div class="mod-cap">Halaman /overview: 5 kartu indikator PostGIS, cuaca 24 jam Hilir vs Hulu, 5 desa teratas, dan kesiapan layanan.</div>
        </div>
        <div>
          <div class="mod-tag">MODUL 01 · /overview</div>
          <h3 class="mod-title">Dashboard Ringkasan Eksekutif &amp; Cuaca 24 Jam</h3>
          <p class="mod-desc">
            Dirancang agar pimpinan daerah menangkap situasi wilayah dalam 30 detik. Seluruh angka terhubung langsung ke basis data PostGIS dengan label asal data yang eksplisit.
          </p>
          <ul class="mod-bullets">
            <li>Menampilkan lokasi terkonfirmasi E1+E2, total kandidat satelit, estimasi bangunan terpapar, puncak hujan 7 hari, dan 301 arsip BPBD.</li>
            <li>Kartu perbandingan prakiraan cuaca 24 jam BMKG + Open-Meteo antara Karawang Kota (Hilir) dan Kertasari, Bandung (Hulu Citarum).</li>
            <li>Daftar 5 desa teratas dapat diklik untuk langsung mengarahkan kamera peta 3D ke desa terkait.</li>
            <li>Panel kesiapan memantau status database, penyimpanan COG, dan jumlah dataset aktif secara langsung.</li>
          </ul>
        </div>
      </article>

      <article class="module-block">
        <div>
          <div class="mod-shot">
            <img src="${shots.map}" alt="Map Explorer 2D dan 3D Kabupaten Karawang hingga DAS Citarum" />
          </div>
          <div class="mod-cap">Halaman /map: batas 309 desa resmi, 6.004 km sungai, zona Sempadan Sungai RTRW, titik rawan 10 m, dan Replay Historis.</div>
        </div>
        <div>
          <div class="mod-tag">MODUL 02 · /map</div>
          <h3 class="mod-title">Map Explorer 2D/3D, Sempadan Sungai &amp; Replay Historis</h3>
          <p class="mod-desc">
            Ruang kerja peta utama yang menyatukan 9 grup layer dari tingkat kabupaten hingga DAS Citarum hulu, lengkap dengan relief 3D bare-earth tanpa biaya API peta.
          </p>
          <ul class="mod-bullets">
            <li><strong>Layer Resmi Sempadan Sungai (RTRW 2025 · K09B):</strong> Menampilkan 1.296 poligon zona sempadan resmi (7.202 ha pada 30 kecamatan) yang dapat diklik untuk inspeksi pola ruang dan kecamatan.</li>
            <li><strong>Replay Historis Banjir &amp; Hujan (FR-17 Tingkat B):</strong> Memutar linimasa 18 bulan kejadian BPBD (mode Bulan Aktif dan Kumulatif) beserta histogram hujan CHIRPS bulanan.</li>
            <li><strong>Highlight Otomatis &amp; Edit di Peta:</strong> Klik desa, fasilitas, atau kejadian menyorot geometri secara jelas; petugas berwenang dapat menambah/menggeser pin langsung di peta.</li>
          </ul>
        </div>
      </article>
    </div>

    <div class="page-footer">
      <span>Dokumen Penawaran &amp; Product Knowledge · Flood Intelligence Platform</span>
      <span class="page-num">Halaman 4 / 8</span>
    </div>
  </section>

  <!-- ==================== HALAMAN 5: TUR MODUL 3 & 4 ==================== -->
  <section class="sheet">
    <div class="page-header">
      <strong>Flood Intelligence Platform untuk Pemerintah Daerah</strong>
      <span>Tur Modul Aplikasi (2/3)</span>
    </div>

    <div class="page-content">
      <div>
        <div class="sec-kicker">04 · Tur Fitur Aplikasi Nyata (Bagian 2 dari 3)</div>
        <h2 class="sec-title">Simulasi Hidrodinamika 2D/3D &amp; Pemantauan Cuaca 10 Tahun</h2>
        <p class="sec-lead">
          Menggabungkan pemodelan fisika aliran banjir 2D berbasiskan raster Float32 COG dengan pemantauan prakiraan cuaca resmi BMKG dan arsip hujan jangka panjang.
        </p>
      </div>

      <article class="module-block">
        <div>
          <div class="mod-shot">
            <img src="${shots.scenarios}" alt="Simulasi Hidrodinamika 2D/3D Deltares SFINCS Kabupaten Karawang" />
          </div>
          <div class="mod-cap">Halaman /scenarios: pemutar 17 langkah waktu, mode 3D DEMNAS 8 m, validasi spasial CSI, dan komparasi alih fungsi lahan RTRW 2025.</div>
        </div>
        <div>
          <div class="mod-tag">MODUL 03 · /scenarios · SCS-CN &amp; WHAT-IF RTRW</div>
          <h3 class="mod-title">Simulasi 2D/3D SFINCS &amp; Dampak Alih Fungsi Lahan</h3>
          <p class="mod-desc">
            Menjalankan solver Deltares SFINCS v2.5.0 pada 235.861 sel (DEMNAS BIG 8 m + infiltrasi SCS Curve Number dari tanah OpenLandMap USDA HSG C-D) untuk membandingkan kondisi eksisting vs alih fungsi zona terbangun RTRW 2025 (40.474 ha).
          </p>
          <ul class="mod-bullets">
            <li>Konversi RTRW 2025 menurunkan retensi tanah zona terbangun 65,6% (CN 80,95 ke 92,49) dan menambah genangan dalam &gt;0,50 m sebesar +976 ha (+4,95%) di 65 desa (tertinggi Wanasari +157 ha, Kalihurip +129 ha, Tegallega +123 ha).</li>
            <li>Dilengkapi evaluasi spasial eksploratif CSI 50,1% vs Sentinel-1 10 m dan cakupan 33/33 titik GPS survei BPBD.</li>
            <li>Banner non-operasional tetap terkunci hingga kalibrasi debit BBWS (D-11/D-20) dan tanggul (D-21) selesai.</li>
          </ul>
        </div>
      </article>

      <article class="module-block">
        <div>
          <div class="mod-shot">
            <img src="${shots.rainfall}" alt="Halaman Curah Hujan dan Prakiraan Cuaca 7 Hari BMKG" />
          </div>
          <div class="mod-cap">Halaman /rainfall: prakiraan cuaca 7 hari BMKG + Open-Meteo (5 titik DAS) di atas arsip hujan harian CHIRPS 2017 sampai 2026.</div>
        </div>
        <div>
          <div class="mod-tag">MODUL 04 · /rainfall</div>
          <h3 class="mod-title">Prakiraan Cuaca 7 Hari BMKG &amp; Arsip Hujan 3.621 Hari</h3>
          <p class="mod-desc">
            Menyediakan konteks hujan harian historis 10 tahun sekaligus prakiraan meteorologis real-time pada 5 simpul strategis dari hulu hingga pesisir.
          </p>
          <ul class="mod-bullets">
            <li>Prakiraan live API Publik Resmi BMKG (slot 3-jaman) dan Open-Meteo (7 hari per jam WIB) di Karawang Kota, Karangligar, Pesisir Cibuaya, Waduk Jatiluhur, dan Hulu Bandung.</li>
            <li>Arsip penuh CHIRPS V3 2017 sampai 2026 (434.520 baris data) mencakup kejadian banjir besar 2020-2021 dengan akumulasi bergulir 3, 7, dan 30 hari.</li>
            <li>Menampilkan catatan hidrologis bahwa hujan di hulu dimoderasi oleh kaskade Waduk Saguling, Cirata, dan Jatiluhur.</li>
          </ul>
        </div>
      </article>
    </div>

    <div class="page-footer">
      <span>Dokumen Penawaran &amp; Product Knowledge · Flood Intelligence Platform</span>
      <span class="page-num">Halaman 5 / 8</span>
    </div>
  </section>

  <!-- ==================== HALAMAN 6: TUR MODUL 5 & 6 ==================== -->
  <section class="sheet">
    <div class="page-header">
      <strong>Flood Intelligence Platform untuk Pemerintah Daerah</strong>
      <span>Tur Modul Aplikasi (3/3)</span>
    </div>

    <div class="page-content">
      <div>
        <div class="sec-kicker">05 · Tur Fitur Aplikasi Nyata (Bagian 3 dari 3)</div>
        <h2 class="sec-title">Peringkat Desa Berimbang E1+E2 &amp; Tata Kelola Satu Data</h2>
        <p class="sec-lead">
          Menutup titik buta radar di permukiman padat sekaligus menyediakan tata kelola katalog data, pemeriksaan kualitas otomatis, dan verifikasi fasilitas oleh OPD teknis.
        </p>
      </div>

      <article class="module-block">
        <div>
          <div class="mod-shot">
            <img src="${shots.ranking}" alt="Tabel Peringkat Desa Berimbang E1 dan E2 Kabupaten Karawang" />
          </div>
          <div class="mod-cap">Halaman /hotspots: peringkat 195 desa menggabungkan bukti satelit E1 dan laporan resmi BPBD E2 serta indikator Sempadan Sungai.</div>
        </div>
        <div>
          <div class="mod-tag">MODUL 05 · /hotspots · FR-10 &amp; FR-16</div>
          <h3 class="mod-title">Peringkat Desa Transparan &amp; Review Titik Rawan 10 m</h3>
          <p class="mod-desc">
            Mengatasi titik buta radar SAR di permukiman padat melalui penggabungan FULL OUTER JOIN antara poligon satelit Sentinel-1 (E1) dan laporan resmi BPBD (E2).
          </p>
          <ul class="mod-bullets">
            <li>Mencakup 195 desa permukiman/campuran (termasuk 57 desa titik buta perkotaan seperti Sukamakmur dan Mekarmulya yang sebelumnya luput dari peta satelit murni).</li>
            <li>Memisahkan sawah KP2B (91.456 ha) dan mengecualikan tambak pesisir (8.217 ha) secara default, serta menandai irisan <strong>Sempadan Sungai RTRW (K09B)</strong> pada indikator E3.</li>
            <li>Setiap keputusan review (konfirmasi/tolak) mewajibkan alasan analis yang dicatat permanen di audit log dan dapat diekspor ke CSV/GeoJSON.</li>
          </ul>
        </div>
      </article>

      <article class="module-block">
        <div>
          <div class="mod-shot">
            <img src="${shots.catalog}" alt="Halaman Katalog Data dan Pemeriksaan Kualitas QA PostGIS" />
          </div>
          <div class="mod-cap">Halaman /data: inventaris dataset aktif lengkap dengan sumber, CRS, resolusi, lisensi, checksum SHA-256, dan status QA.</div>
        </div>
        <div>
          <div class="mod-tag">MODUL 06 · /data, /facilities &amp; /admin</div>
          <h3 class="mod-title">Katalog Data QA, Verifikasi Fasilitas &amp; Kontrol OPD</h3>
          <p class="mod-desc">
            Memudahkan Diskominfo dan pimpinan OPD mengaudit asal-usul setiap layer peta sebelum digunakan dalam rapat koordinasi maupun dokumen perencanaan.
          </p>
          <ul class="mod-bullets">
            <li>Mencatat seluruh dataset aktif (termasuk batas desa D-01, sungai D-09, RTRW KP2B/Tambak, Sempadan Sungai K09B, BPBD D-10, CHIRPS, SFINCS) beserta lisensi dan batasannya.</li>
            <li>Antrean verifikasi fasilitas (/facilities) memungkinkan Dinkes dan Disdik meninjau 1.903 titik OSM satuan maupun massal dengan pelindungan manual_override.</li>
            <li>Halaman /admin menyediakan manajemen akun 4 peran (Admin, Analyst, Operator, Viewer) dan penelusuran penuh log audit aktivitas.</li>
          </ul>
        </div>
      </article>
    </div>

    <div class="page-footer">
      <span>Dokumen Penawaran &amp; Product Knowledge · Flood Intelligence Platform</span>
      <span class="page-num">Halaman 6 / 8</span>
    </div>
  </section>

  <!-- ==================== HALAMAN 7: PAKET IMPLEMENTASI & KEBUTUHAN DATA ==================== -->
  <section class="sheet">
    <div class="page-header">
      <strong>Flood Intelligence Platform untuk Pemerintah Daerah</strong>
      <span>Skema Implementasi &amp; Data Resmi</span>
    </div>

    <div class="page-content">
      <div>
        <div class="sec-kicker">06 · Ruang Lingkup Kerja Sama &amp; Kesiapan Data</div>
        <h2 class="sec-title">Tahapan implementasi terukur dari pilot hingga operasional Pemda</h2>
        <p class="sec-lead">
          Pemda dapat memulai dari tahap adaptasi wilayah yang cepat lalu meningkat secara bertahap sesuai ketersediaan data resmi OPD dan instansi vertikal (BIG, BBWS, PJT II, BMKG).
        </p>
      </div>

      <div>
        <h3 class="sub-title">Tiga Paket Implementasi Bertahap</h3>
        <table class="doc-table">
          <thead>
            <tr>
              <th style="width:20%;">Tahap / Paket</th>
              <th style="width:43%;">Keluaran Utama untuk Pemda</th>
              <th style="width:37%;">Kebutuhan Kolaborasi Pemda</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Paket 1: Pilot &amp; Adaptasi Wilayah</td>
              <td>Konfigurasi wilayah &amp; CRS UTM daerah, impor batas desa, sungai/irigasi, zona Sempadan Sungai RTRW, arsip BPBD awal, arsip hujan 10 tahun, cuaca BMKG live, peta 2D/3D, Replay Historis, dan alur verifikasi.</td>
              <td>Batas administrasi desa/kelurahan, peta pola ruang RTRW, arsip kejadian awal BPBD, dan penunjukan narahubung teknis OPD.</td>
            </tr>
            <tr>
              <td>Paket 2: Operasional Daerah (v1-validated)</td>
              <td>Instalasi on-premise di server Diskominfo (HTTPS, RBAC antar-OPD), penggantian DEM ke <strong>DEMNAS BIG Float32 (8 m) + HAND internal</strong> (lolos sunset gate lisensi), validasi akurasi SAR 10 m, dan integrasi data resmi faskes/penduduk/penakar hujan.</td>
              <td>Server/VPS Diskominfo, DEMNAS BIG Float32, arsip lengkap BPBD (mencakup banjir besar 2020-2021), data faskes Dinkes/Disdik, BPS penduduk, dan data TMA simpul sungai (BBWS/PJT II).</td>
            </tr>
            <tr>
              <td>Paket 3: Simulasi 2D Terkalibrasi &amp; SOP Dini (Opsional)</td>
              <td>Kalibrasi simulasi hidrodinamika 2D compound flooding (Deltares SFINCS) dan/atau impor resmi hasil HEC-RAS 2D BBWS untuk skenario tanggul/pompa, serta integrasi alur peringatan dini sesuai SOP BPBD.</td>
              <td>DTM/LiDAR perkotaan, penampang sungai dan elevasi tanggul (D-21), seri debit dan rating curve (D-20), pasang surut BIG (D-25), aturan operasi waduk (D-24), dan SOP otorisasi BPBD.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div>
        <h3 class="sub-title">Ringkasan Status Data Pilot Karawang &amp; Daftar Permintaan Prioritas</h3>
        <table class="doc-table compact">
          <thead>
            <tr>
              <th style="width:10%;">Kode</th>
              <th style="width:28%;">Dataset Resmi</th>
              <th style="width:24%;">Instansi Sumber</th>
              <th style="width:15%;">Status Pilot</th>
              <th style="width:23%;">Peran di Platform</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>D-01</td>
              <td>Batas Kab, Kec &amp; 309 Desa</td>
              <td>Pemkab Karawang / BIG</td>
              <td><span class="badge badge-ok">Terimpor</span></td>
              <td>Agregasi wilayah &amp; peringkat desa.</td>
            </tr>
            <tr>
              <td>D-09</td>
              <td>Sungai, Irigasi &amp; Drainase</td>
              <td>BIG RBI 25K &amp; DPUPR</td>
              <td><span class="badge badge-ok">Terimpor</span></td>
              <td>5.674 segmen (6.004 km) &amp; alur SFINCS.</td>
            </tr>
            <tr>
              <td>D-14/15</td>
              <td>RTRW Sawah KP2B, Tambak &amp; Sempadan K09B</td>
              <td>Pemkab Karawang (RTRW 2025)</td>
              <td><span class="badge badge-ok">Terimpor / Siap</span></td>
              <td>Anti-bias sawah/tambak &amp; zona Sempadan Sungai resmi.</td>
            </tr>
            <tr>
              <td>D-10</td>
              <td>Arsip Kejadian Banjir</td>
              <td>BPBD Kab. Karawang</td>
              <td><span class="badge badge-info">Parsial (301)</span></td>
              <td>Butuh pelengkap arsip 2020-2021 &amp; 2026.</td>
            </tr>
            <tr>
              <td>D-18</td>
              <td>Fasilitas Penting &amp; Evakuasi</td>
              <td>Dinkes, Disdik, BPBD</td>
              <td><span class="badge badge-info">Parsial (65)</span></td>
              <td>Melengkapi 1.903 titik OSM unverified.</td>
            </tr>
            <tr>
              <td>D-03</td>
              <td>DEMNAS BIG (Float32, 8 m) + HAND Internal</td>
              <td>BIG (10/10 lembar Karawang)</td>
              <td><span class="badge badge-ok">Terimpor · Lolos Gate</span></td>
              <td>Menutup Sunset Gate ADR-037 (bebas FABDEM &amp; MERIT).</td>
            </tr>
            <tr>
              <td>D-11/25</td>
              <td>TMA 5 Simpul &amp; Pasang Surut</td>
              <td>BBWS Citarum, PJT II, BIG</td>
              <td><span class="badge badge-warn">Diminta</span></td>
              <td>Konteks waduk/backwater &amp; kalibrasi SFINCS.</td>
            </tr>
            <tr>
              <td>D-12/17</td>
              <td>Pos Hujan &amp; Penduduk Desa</td>
              <td>BMKG, BBWS, BPS/Dukcapil</td>
              <td><span class="badge badge-warn">Diminta</span></td>
              <td>Kalibrasi CHIRPS &amp; paparan penduduk resmi.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="note-box">
        <strong>Rujukan Formulir Teknis Lengkap:</strong> Format rinci penerimaan berkas (GeoPackage/GeoTIFF Float32, datum EGM2008), templat CSV kejadian banjir (Lampiran A), dan spesifikasi pos TMA/hujan (Lampiran B) tersedia pada dokumen pendamping <em>PERMINTAAN_DATA_PEMDA.md</em>.
      </div>
    </div>

    <div class="page-footer">
      <span>Dokumen Penawaran &amp; Product Knowledge · Flood Intelligence Platform</span>
      <span class="page-num">Halaman 7 / 8</span>
    </div>
  </section>

  <!-- ==================== HALAMAN 8: TATA KELOLA, KEAMANAN & LANGKAH LANJUT ==================== -->
  <section class="sheet">
    <div class="page-header">
      <strong>Flood Intelligence Platform untuk Pemerintah Daerah</strong>
      <span>Tata Kelola, Keamanan &amp; Kontak</span>
    </div>

    <div class="page-content" style="gap:10px;padding:6mm 16mm 5mm;">
      <div>
        <div class="sec-kicker">07 · Tata Kelola Lisensi, Keamanan &amp; Kedaulatan Data</div>
        <h2 class="sec-title">Transparansi ilmiah dan kendali penuh di tangan Pemerintah Daerah</h2>
        <p class="sec-lead">
          Setiap batasan data dan persyaratan lisensi disampaikan secara terbuka sejak tahap penawaran untuk menjamin kepatuhan hukum, akuntabilitas teknis, dan keamanan data internal instansi.
        </p>
      </div>

      <div class="two-col" style="gap:12px;">
        <div class="soft-panel" style="padding:9px 11px;">
          <h3 class="sub-title">Kepatuhan Lisensi &amp; Sunset Gate (ADR-037)</h3>
          <ul class="clean-list" style="font-size:8.3pt;">
            <li><strong>Sunset Gate ADR-037 Tertutup pada Pilot Karawang:</strong> Komponen non-komersial <em>FABDEM 30 m</em> dan <em>MERIT Hydro HAND</em> telah digantikan 100% oleh <strong>10/10 lembar DEMNAS Resmi BIG v1.0 (Float32, 8 m, EGM2008)</strong> dan <strong>HAND Internal</strong> berbasis jaringan sungai resmi D-09.</li>
            <li><strong>Adaptasi Daerah Mitra Baru:</strong> Untuk Pemda di luar Karawang, lembar DEMNAS BIG sesuai NLP daerah atau LiDAR Pemda langsung dipakai sejak tahap awal agar bebas ketergantungan lisensi non-komersial.</li>
            <li><strong>Kejujuran Simulasi 2D:</strong> Constraint database mengunci status operasional sehingga skenario SFINCS tidak dapat ditandai operasional sebelum kalibrasi resmi BBWS/PJT II selesai.</li>
          </ul>
        </div>

        <div class="soft-panel" style="padding:9px 11px;">
          <h3 class="sub-title">Keamanan &amp; Kedaulatan Infrastruktur (ADR-038)</h3>
          <ul class="clean-list" style="font-size:8.3pt;">
            <li><strong>100% On-Premise Diskominfo:</strong> Seluruh database PostGIS, raster COG, API, dan web dapat dijalankan mandiri di server Pemda tanpa mengirim data sensitif ke pihak ketiga.</li>
            <li><strong>Keamanan Akses Berbasis Peran:</strong> Sesi cookie terenkripsi (HttpOnly + CSRF), kata sandi Argon2id, RBAC 4 peran (Admin, Analyst, Operator, Viewer), dan TiTiler allowlist UUID pencegah SSRF.</li>
            <li><strong>Audit &amp; Preservasi Verifikasi:</strong> Visibilitas default dataset terkunci <code>internal</code>, seluruh perubahan tercatat di <code>audit_logs</code> permanen, dan status <code>manual_override</code> melindungi edit petugas.</li>
          </ul>
        </div>
      </div>

      <div class="soft-panel" style="border:1px solid var(--hairline);background:#ffffff;padding:9px 12px;">
        <h3 class="sub-title">Fleksibilitas Penyesuaian Metode &amp; Ketentuan Resmi (Prototipe ke Implementasi)</h3>
        <div class="three-col" style="font-size:7.9pt;color:var(--ink-2);line-height:1.42;">
          <div><strong>Standar BNPB &amp; BBWS:</strong> Kelas bahaya kedalaman/kecepatan dapat diselaraskan dengan standar BNPB/InaRISK atau DPUPR; modul 2D engine-agnostic mendukung impor resmi HEC-RAS 2D, MIKE, maupun SFINCS.</div>
          <div><strong>RTRW/RDTR &amp; Satu Data:</strong> Layer tata ruang (RTRW, RDTR 1:5.000, KRB, Sempadan K09B), kode Kemendagri/BPS, serta DEMNAS BIG 8 m atau LiDAR dapat diperbarui berkala sesuai standar KUGI/Walidata.</div>
          <div><strong>SOP &amp; Integrasi OPD:</strong> Ambang Siaga III/II/I pos TMA mengikuti SK resmi BBWS/PJT II/BPBD, disertai penyesuaian format laporan dinas, hak akses RBAC, serta integrasi API telemetri atau SSO Pemda.</div>
        </div>
      </div>

      <div>
        <h3 class="sub-title">Rencana Tindak Lanjut Paparan &amp; Adopsi di Pemerintah Daerah</h3>
        <div class="three-col" style="gap:10px;">
          <div class="soft-panel" style="padding:9px 11px;">
            <div class="mod-tag">LANGKAH 01 · 30 MENIT</div>
            <h3 class="sub-title" style="font-size:9.3pt;">Sesi Demo Langsung Lintas OPD</h3>
            <p style="font-size:8pt;color:var(--ink-2);">
              Peninjauan aplikasi aktif (Peta 2D/3D, Sempadan Sungai RTRW, Simulasi SFINCS, Cuaca BMKG, dan Peringkat Desa) bersama BPBD, Bappeda, DPUPR, dan Diskominfo.
            </p>
          </div>
          <div class="soft-panel" style="padding:9px 11px;">
            <div class="mod-tag">LANGKAH 02 · 1-2 MINGGU</div>
            <h3 class="sub-title" style="font-size:9.3pt;">Penetapan Profil Wilayah &amp; Data</h3>
            <p style="font-size:8pt;color:var(--ink-2);">
              Pengisian profil konfigurasi daerah, penyesuaian metode/SOP OPD, pengumpulan data resmi Tahap 1 (DEMNAS BIG, BPBD, RTRW), dan penunjukan walidata.
            </p>
          </div>
          <div class="soft-panel" style="padding:9px 11px;">
            <div class="mod-tag">LANGKAH 03 · BERTAHAP</div>
            <h3 class="sub-title" style="font-size:9.3pt;">Instalasi Server &amp; Pendampingan</h3>
            <p style="font-size:8pt;color:var(--ink-2);">
              Pemasangan stack Docker di server Diskominfo, pelatihan operator verifikasi fasilitas/kejadian banjir, serta perluasan menuju model 2D terkalibrasi.
            </p>
          </div>
        </div>
      </div>

      <div class="cta-box" style="margin-top:auto;">
        <div>
          <h3>Jadwalkan Sesi Paparan &amp; Demo Langsung</h3>
          <p>
            Aplikasi pilot berjalan aktif dan siap didemonstrasikan secara langsung bersama tim teknis maupun pimpinan perangkat daerah, lengkap dengan dokumentasi arsitektur, katalog data, dan rencana integrasi data resmi Pemda.
          </p>
        </div>
        <div class="cta-contact">
          <strong>Singgih Hamdani</strong>
          Pengembang Flood Intelligence Platform<br />
          <span class="cta-email">singgihhamdani4@gmail.com</span><br />
          <span style="font-size:7.6pt;color:#94a3b8;">Pilot Referensi: Kabupaten Karawang, Jawa Barat</span>
        </div>
      </div>
    </div>

    <div class="page-footer">
      <span>Dokumen Penawaran &amp; Product Knowledge · Flood Intelligence Platform</span>
      <span class="page-num">Halaman 8 / 8</span>
    </div>
  </section>
</body>
</html>
`;
}

async function main() {
  const shots = loadLiveShots();
  const html = buildHtml(shots);

  fs.mkdirSync(OUT_DIR, { recursive: true });
  fs.writeFileSync(OUT_HTML, html, "utf-8");

  const emDashCount = (html.match(/—/g) || []).length;
  const githubCount = (html.match(/github/gi) || []).length;

  const channel = resolveChannel();
  const browser = await chromium.launch({ headless: true, ...(channel ? { channel } : {}) });
  try {
    const page = await browser.newPage({ viewport: { width: 1240, height: 1754 } });
    await page.goto(`file:///${OUT_HTML.replace(/\\/g, "/")}`, { waitUntil: "networkidle" });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(250);

    // Check overflow inside every .sheet (297mm height)
    const sheetAudit = await page.evaluate(() => {
      return Array.from(document.querySelectorAll(".sheet")).map((el, idx) => ({
        page: idx + 1,
        clientH: Math.round(el.clientHeight),
        scrollH: Math.round(el.scrollHeight),
        overflowY: el.scrollHeight > el.clientHeight + 2,
      }));
    });
    console.log("SHEET_AUDIT:", JSON.stringify(sheetAudit));

    await page.pdf({
      path: OUT_PDF,
      format: "A4",
      printBackground: true,
      preferCSSPageSize: true,
      margin: { top: "0mm", right: "0mm", bottom: "0mm", left: "0mm" },
    });
  } finally {
    await browser.close();
  }

  const pdfMb = (fs.statSync(OUT_PDF).size / (1024 * 1024)).toFixed(2);
  const htmlMb = (fs.statSync(OUT_HTML).size / (1024 * 1024)).toFixed(2);
  console.log(`Generated HTML: ${OUT_HTML} (${htmlMb} MB)`);
  console.log(`Generated PDF : ${OUT_PDF} (${pdfMb} MB) | Em-dash: ${emDashCount} | GitHub refs: ${githubCount}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
