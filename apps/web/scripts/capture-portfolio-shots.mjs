/**
 * Captures 6 fresh, fully-rendered 1440x860 screenshots of the live upgraded
 * Flood Intelligence Platform (Karawang) for the standalone HTML portfolio.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "..", "..");
const OUT_DIR = path.join(REPO_ROOT, "docs", "portfolio", "_shots_tmp");
const BASE_URL = process.env.PORTFOLIO_BASE_URL ?? "http://127.0.0.1:3010";

function resolveChannel() {
  if (fs.existsSync(chromium.executablePath())) return undefined;
  if (process.platform === "win32") {
    if (fs.existsSync("C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe")) return "chrome";
    if (fs.existsSync("C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe")) return "msedge";
  }
  return undefined;
}

async function waitQuiet(page, ms = 1800) {
  await page.waitForLoadState("networkidle", { timeout: 25000 }).catch(() => {});
  await page.evaluate(() => document.fonts?.ready).catch(() => {});
  await page.waitForTimeout(ms);
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    channel: resolveChannel(),
    args: [
      "--use-gl=angle",
      "--use-angle=swiftshader",
      "--enable-webgl",
      "--ignore-gpu-blocklist",
    ],
  });

  const context = await browser.newContext({
    viewport: { width: 1440, height: 860 },
    deviceScaleFactor: 1.5,
    locale: "id-ID",
  });
  const page = await context.newPage();

  // 1. Overview (with new BMKG + Open-Meteo Hilir vs Hulu weather card)
  console.log("[1/6] Capturing /overview ...");
  await page.goto(`${BASE_URL}/overview`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await page.waitForSelector("text=Prakiraan Cuaca", { timeout: 20000 }).catch(() => {});
  await waitQuiet(page, 1800);
  await page.screenshot({ path: path.join(OUT_DIR, "01-overview.jpg"), type: "jpeg", quality: 86 });

  // 2. 2D/3D Hydrodynamic Scenarios (real Deltares SFINCS on DEMNAS BIG 8 m + click Medankarya)
  console.log("[2/6] Capturing /scenarios ...");
  await page.goto(`${BASE_URL}/scenarios`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await page.waitForSelector("text=Medankarya", { timeout: 25000 }).catch(() => {});
  await waitQuiet(page, 3500);
  const topVillageBtn = page.getByRole("button", { name: "Medankarya" }).first();
  if (await topVillageBtn.isVisible().catch(() => false)) {
    await topVillageBtn.click();
    await page.waitForSelector("text=2,44 m", { timeout: 15000 }).catch(() => {});
    await waitQuiet(page, 2500);
  }
  await page.evaluate(() => {
    window.scrollTo(0, 0);
    const main = document.getElementById("main-content");
    if (main) main.scrollTo(0, 0);
  });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT_DIR, "02-scenarios.jpg"), type: "jpeg", quality: 86 });

  // 3. Map Explorer (Karawang with boundaries, full 5,674 rivers, Sempadan RTRW K09B, hotspots & BPBD events)
  console.log("[3/6] Capturing /map ...");
  await page.goto(
    `${BASE_URL}/map?layers=karawang-admin-boundaries,karawang-rivers-osm,karawang-sempadan-sungai-rtrw,karawang-inundation-hotspots,karawang-flood-events`,
    { waitUntil: "domcontentloaded", timeout: 30000 },
  );
  await waitQuiet(page, 4500);
  await page.screenshot({ path: path.join(OUT_DIR, "03-map.jpg"), type: "jpeg", quality: 86 });

  // 4. Real-Time Weather Forecast (BMKG + Open-Meteo 7-day) + CHIRPS Archive on /rainfall
  console.log("[4/6] Capturing /rainfall ...");
  await page.goto(`${BASE_URL}/rainfall`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await page.waitForSelector("text=BMKG Resmi Aktif", { timeout: 20000 }).catch(() => {});
  await waitQuiet(page, 1800);
  await page.screenshot({ path: path.join(OUT_DIR, "04-rainfall.jpg"), type: "jpeg", quality: 86 });

  // 5. Balanced E1 + E2 Village Ranking on /hotspots?tab=ranking
  console.log("[5/6] Capturing /hotspots?tab=ranking ...");
  await page.goto(`${BASE_URL}/hotspots?tab=ranking`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await page.waitForSelector("table", { timeout: 20000 }).catch(() => {});
  await waitQuiet(page, 1600);
  await page.screenshot({ path: path.join(OUT_DIR, "05-hotspots-ranking.jpg"), type: "jpeg", quality: 86 });

  // 6. Data Catalog & QA Governance on /data
  console.log("[6/6] Capturing /data ...");
  await page.goto(`${BASE_URL}/data`, { waitUntil: "domcontentloaded", timeout: 30000 });
  await page.waitForSelector("text=Katalog Data", { timeout: 20000 }).catch(() => {});
  await waitQuiet(page, 1600);
  await page.screenshot({ path: path.join(OUT_DIR, "06-data-catalog.jpg"), type: "jpeg", quality: 86 });

  await browser.close();

  const files = fs.readdirSync(OUT_DIR).sort();
  let totalKb = 0;
  for (const f of files) {
    const kb = Math.round(fs.statSync(path.join(OUT_DIR, f)).size / 1024);
    totalKb += kb;
    console.log(`  Saved ${f} (${kb} KB)`);
  }
  console.log(`Total 6 screenshots: ${totalKb} KB`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
