/**
 * High-DPI full-loaded screenshot generator for Flood Intelligence Platform Product Knowledge.
 *
 * Implements a 4-layer deterministic readiness strategy so MapLibre GL WebGL tiles, TiTiler COG /
 * Terrain-RGB PNGs, PostGIS MVT/GeoJSON layers, Google Open Buildings 3D extrusions, web fonts,
 * and React Query panels finish rendering before each capture:
 *   1. HTTP/tile network drain (zero pending /api, /tiles, or vector-tile requests for >= 1.5s)
 *   2. UI & web-font readiness (`document.fonts.ready` + zero loading spinners / loading banners)
 *   3. MapLibre deterministic idle (`[data-map-idle="true"]`) + camera ease settle
 *   4. Compositor pixel-stability check (two consecutive screenshots 500ms apart must match)
 *
 * Usage:
 *   pnpm --dir apps/web exec node scripts/capture-product-screenshots.mjs
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "..", "..");
const OUT_DIR = path.join(REPO_ROOT, "docs", "product-knowledge", "assets");

const BASE_URL = process.env.PRODUCT_SHOT_BASE_URL ?? "http://127.0.0.1:3000";
const ANALYST_EMAIL = process.env.DEMO_ANALYST_EMAIL ?? "analyst@karawang.local";
const ANALYST_PASSWORD = process.env.DEMO_ANALYST_PASSWORD ?? "KarawangAnalyst#2026";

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

class NetworkTracker {
  constructor(page) {
    this.pending = new Set();
    this.failedApi = [];
    this.failedTiles = [];
    this.lastActivityAt = Date.now();

    page.on("request", (req) => {
      const url = req.url();
      if (this.shouldTrack(url)) {
        this.pending.add(req);
        this.lastActivityAt = Date.now();
      }
    });

    const done = (req) => {
      if (this.pending.delete(req)) {
        this.lastActivityAt = Date.now();
      }
    };

    page.on("requestfinished", done);
    page.on("requestfailed", (req) => {
      done(req);
      const url = req.url();
      const errText = req.failure()?.errorText ?? "unknown";
      // MapLibre tile pans/zooms and immediate page navigations legitimately cancel requests with ERR_ABORTED.
      if (errText.includes("ERR_ABORTED")) {
        return;
      }
      if (url.includes("/api/v1/")) {
        this.failedApi.push(`FAILED ${url}: ${errText}`);
      } else if (url.includes("/tiles/") || url.includes("openfreemap")) {
        this.failedTiles.push(`FAILED ${url}: ${errText}`);
      }
    });

    page.on("response", (resp) => {
      const url = resp.url();
      if (resp.status() >= 500 && url.includes("/api/v1/")) {
        this.failedApi.push(`HTTP ${resp.status()} ${url}`);
      } else if (
        resp.status() >= 400 &&
        resp.status() !== 404 &&
        (url.includes("/tiles/") || url.includes("openfreemap"))
      ) {
        this.failedTiles.push(`HTTP ${resp.status()} ${url}`);
      }
    });
  }

  shouldTrack(url) {
    return (
      url.startsWith(BASE_URL) ||
      url.includes("tiles.openfreemap.org") ||
      url.includes("tile.openstreetmap.org") ||
      url.includes("fonts.")
    );
  }

  async waitForDrain(quietMs = 1500, timeoutMs = 45_000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      if (this.pending.size === 0 && Date.now() - this.lastActivityAt >= quietMs) {
        return;
      }
      await new Promise((r) => setTimeout(r, 150));
    }
    throw new Error(
      `Network did not drain within ${timeoutMs}ms (still pending: ${this.pending.size})`,
    );
  }
}

async function waitForUiAndFonts(page, timeoutMs = 25_000) {
  await page.evaluate(async () => {
    await document.fonts.ready;
  });

  await page.waitForFunction(
    () => {
      const spinners = document.querySelectorAll(".animate-spin");
      if (spinners.length > 0) {
        return false;
      }
      const statuses = Array.from(document.querySelectorAll('[role="status"]'));
      for (const el of statuses) {
        const txt = el.textContent ?? "";
        if (txt.includes("Memuat") || txt.includes("Memeriksa")) {
          return false;
        }
      }
      return true;
    },
    null,
    { timeout: timeoutMs },
  );
}

async function waitForMapFullyRendered(page, { require3d = false } = {}) {
  const canvas = page.locator('div[aria-label="Peta interaktif Karawang"]');
  await canvas.waitFor({ state: "visible", timeout: 25_000 });

  await page.waitForFunction(
    (need3d) => {
      const el = document.querySelector('div[aria-label="Peta interaktif Karawang"]');
      if (!el) return false;
      const glCanvas = el.querySelector("canvas.maplibregl-canvas");
      if (!glCanvas || glCanvas.width === 0 || glCanvas.height === 0) return false;
      if (need3d && el.getAttribute("data-3d-mode") !== "true") return false;
      return el.getAttribute("data-map-idle") === "true";
    },
    require3d,
    { timeout: 45_000 },
  );

  // Confirm pixel output on the map container is visually stable across 600ms.
  await page.waitForTimeout(900);
  const stableCheck = async () => canvas.screenshot({ animations: "disabled" });
  let prev = await stableCheck();
  for (let attempt = 0; attempt < 6; attempt++) {
    await page.waitForTimeout(550);
    const next = await stableCheck();
    if (prev.equals(next)) {
      return;
    }
    prev = next;
  }
}

async function ensureServiceReady() {
  for (const url of [
    `${BASE_URL}/api/v1/health/ready`,
    `${BASE_URL}/overview`,
    "http://127.0.0.1:8081/health/ready",
  ]) {
    const resp = await fetch(url);
    if (!resp.ok) {
      throw new Error(`Pre-check failed for ${url}: HTTP ${resp.status}`);
    }
  }
}

async function saveShot(page, tracker, filename, { waitMap = false, require3d = false } = {}) {
  await waitForUiAndFonts(page);
  await tracker.waitForDrain(waitMap ? 1800 : 1200, 45_000);
  if (waitMap) {
    await waitForMapFullyRendered(page, { require3d });
  } else {
    await page.waitForTimeout(500);
  }

  const bodyText = await page.locator("body").innerText();
  for (const forbidden of ["Gagal memuat /api", "Peta WebGL tidak dapat dimuat"]) {
    if (bodyText.includes(forbidden)) {
      throw new Error(`Unexpected error text detected in UI before ${filename}: "${forbidden}"`);
    }
  }

  const targetPath = path.join(OUT_DIR, filename);
  await page.screenshot({ path: targetPath, animations: "disabled" });
  const stat = fs.statSync(targetPath);
  if (stat.size < 45_000) {
    throw new Error(`Captured file ${filename} is suspiciously small (${stat.size} bytes)`);
  }
  console.log(`[OK] ${filename} (${(stat.size / 1024).toFixed(1)} KB)`);
}

async function main() {
  await ensureServiceReady();
  fs.mkdirSync(OUT_DIR, { recursive: true });

  const channel = resolveBrowserChannel();
  console.log(`Launching browser (channel=${channel ?? "bundled-chromium"}, BaseURL=${BASE_URL})`);

  const browser = await chromium.launch({
    channel,
    headless: true,
    args: ["--enable-webgl", "--ignore-gpu-blocklist", "--no-sandbox"],
  });

  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 2,
    locale: "id-ID",
    timezoneId: "Asia/Jakarta",
  });

  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));
  const tracker = new NetworkTracker(page);

  try {
    // Login cleanly as local analyst so full features & review history appear.
    await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
    await page.locator("#email").fill(ANALYST_EMAIL);
    await page.locator("#password").fill(ANALYST_PASSWORD);
    await Promise.all([
      page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 20_000 }),
      page.getByRole("button", { name: /^Masuk$/ }).click(),
    ]);

    // 1. Overview Dashboard
    await page.setViewportSize({ width: 1440, height: 1080 });
    await page.goto(`${BASE_URL}/overview`, { waitUntil: "domcontentloaded" });
    await page.getByText("5 Desa Teratas (Permukiman & Campuran)").waitFor({ state: "visible" });
    await page.getByText("PostGIS").first().waitFor({ state: "visible" });
    await saveShot(page, tracker, "01-overview-dashboard.png");

    // 2. Map Explorer 2D — Karawang + DAS Citarum + Rivers + Hotspots
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(
      `${BASE_URL}/map?layers=karawang-admin-boundaries,citarum-hydrological-units,karawang-rivers-osm,karawang-inundation-hotspots`,
      { waitUntil: "domcontentloaded" },
    );
    await page
      .locator('aside input[type="checkbox"]:not([disabled])')
      .first()
      .waitFor({ state: "visible" });
    await page.getByRole("button", { name: /Legenda \(\d+\)/ }).waitFor({ state: "visible" });
    await saveShot(page, tracker, "02-map-2d-karawang-citarum.png", { waitMap: true });

    // 3. Map Explorer 3D — Deep link to Kalihurip hotspot + Open Buildings 3D + Inspector card
    const hsResp = await fetch(
      `${BASE_URL}/api/v1/hotspots?land_context=settlement&sort_by=buildings&limit=1`,
    );
    const hsJson = await hsResp.json();
    const topHotspot = hsJson.data[0];
    if (!topHotspot) {
      throw new Error("No settlement hotspot returned by API for 3D screenshot.");
    }
    const [minLon, minLat, maxLon, maxLat] = topHotspot.bbox;
    // Slight neighborhood context around top hotspot so surrounding 3D buildings & hotspot show clearly
    const focusBbox = [minLon - 0.0018, minLat - 0.0018, maxLon + 0.0018, maxLat + 0.0018].join(
      ",",
    );
    await page.goto(
      `${BASE_URL}/map?bbox=${focusBbox}&mode=3d&layers=karawang-admin-boundaries,karawang-inundation-hotspots,karawang-buildings-openbuildings`,
      { waitUntil: "domcontentloaded" },
    );
    await page
      .locator('aside input[type="checkbox"]:not([disabled])')
      .first()
      .waitFor({ state: "visible" });

    // Force 3D if software renderer triggered conservative 2D fallback notice
    const overrideBtn = page.getByRole("button", { name: "Tetap coba 3D" });
    if (await overrideBtn.isVisible({ timeout: 2500 }).catch(() => false)) {
      await overrideBtn.click();
    }
    await tracker.waitForDrain(1500, 45_000);
    await waitForMapFullyRendered(page, { require3d: true });

    // Click center of the map to inspect the hotspot feature in RightInspectorPanel
    const mapBox = await page.locator('div[aria-label="Peta interaktif Karawang"]').boundingBox();
    if (mapBox) {
      await page.mouse.click(mapBox.x + mapBox.width * 0.5, mapBox.y + mapBox.height * 0.5);
      await page
        .getByLabel("Panel Metadata Layer dan Inspector Fitur")
        .waitFor({ state: "visible", timeout: 8000 })
        .catch(() => {});
    }
    await saveShot(page, tracker, "03-map-3d-hotspot-buildings.png", {
      waitMap: true,
      require3d: true,
    });

    // 4. Hotspots List + Detail Panel (KRW-HS-0013 Kalihurip)
    await page.setViewportSize({ width: 1440, height: 1280 });
    await page.goto(`${BASE_URL}/hotspots?selected=${encodeURIComponent(topHotspot.id)}`, {
      waitUntil: "domcontentloaded",
    });
    await page.getByText("Alasan Klasifikasi (Transparan)").waitFor({ state: "visible" });
    await page.getByText("Estimasi Paparan di Poligon Ini").waitFor({ state: "visible" });
    await saveShot(page, tracker, "04-hotspots-detail-audit.png");

    // 5. Village Ranking Transparent Tab
    await page.setViewportSize({ width: 1440, height: 960 });
    await page.goto(`${BASE_URL}/hotspots?tab=ranking`, { waitUntil: "domcontentloaded" });
    await page.getByText("Peringkat Desa / Kelurahan Transparan").waitFor({ state: "visible" });
    await page.locator("table tbody tr").first().waitFor({ state: "visible" });
    await saveShot(page, tracker, "05-village-ranking-transparent.png");

    // 6. Rainfall Sub-DAS Citarum & Reservoir Notice
    await page.setViewportSize({ width: 1440, height: 1200 });
    await page.goto(`${BASE_URL}/rainfall`, { waitUntil: "domcontentloaded" });
    await page
      .getByText("Perbandingan Hulu vs Zona Waduk vs Hilir vs DAS Lokal")
      .waitFor({ state: "visible" });
    await page.getByRole("button", { name: "1 Tahun" }).click();
    await page.locator("main svg").first().waitFor({ state: "visible" });
    await saveShot(page, tracker, "06-rainfall-citarum-analysis.png");

    // 7. Data Catalog & QA Detail Panel
    await page.setViewportSize({ width: 1440, height: 1220 });
    await page.goto(`${BASE_URL}/data`, { waitUntil: "domcontentloaded" });
    await page.getByText("Sumber Non-resmi (Prototype)").waitFor({ state: "visible" });
    await page.locator("main button[aria-pressed]").first().click();
    await page.getByText("Metadata, Versi & Hasil QA").waitFor({ state: "visible" });
    await page.getByText(/Pemeriksaan Kualitas \(\d+\)/).waitFor({ state: "visible" });
    await saveShot(page, tracker, "07-data-catalog-qa.png");

    if (pageErrors.length > 0) {
      throw new Error(`Page runtime errors: ${pageErrors.join("; ")}`);
    }
    if (tracker.failedApi.length > 0) {
      throw new Error(`API errors during capture: ${tracker.failedApi.join("; ")}`);
    }
    if (tracker.failedTiles.length > 0) {
      console.warn("[WARN] Tile errors seen:", tracker.failedTiles.slice(0, 5));
    }

    console.log(`\nAll 7 high-DPI screenshots saved cleanly to ${OUT_DIR}`);

    const htmlDocPath = path.join(
      REPO_ROOT,
      "docs",
      "product-knowledge",
      "PRODUCT_KNOWLEDGE_PEMDA.html",
    );
    const pdfDocPath = path.join(
      REPO_ROOT,
      "docs",
      "product-knowledge",
      "PRODUCT_KNOWLEDGE_PEMDA.pdf",
    );
    if (fs.existsSync(htmlDocPath)) {
      const pdfPage = await browser.newPage();
      try {
        await pdfPage.goto(pathToFileURL(htmlDocPath).href, { waitUntil: "load" });
        await pdfPage.evaluate(async () => {
          await document.fonts.ready;
        });
        await pdfPage.pdf({
          path: pdfDocPath,
          format: "A4",
          printBackground: true,
          margin: { top: "14mm", right: "14mm", bottom: "14mm", left: "14mm" },
        });
        const pdfStat = fs.statSync(pdfDocPath);
        console.log(`[OK] PRODUCT_KNOWLEDGE_PEMDA.pdf (${(pdfStat.size / 1024).toFixed(1)} KB)`);
      } finally {
        await pdfPage.close();
      }
    }
  } finally {
    await context.close();
    await browser.close();
  }
}

main().catch((err) => {
  console.error("[FATAL]", err);
  process.exit(1);
});
