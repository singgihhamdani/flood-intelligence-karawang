/**
 * Full-HD (1920x1080, 30 fps) product showcase video generator for Flood Intelligence Platform.
 *
 * Uses CDP Page.startScreencast with exact monotonic per-frame durations and a strict
 * 5-layer map-readiness gate so loading pauses, basemap style swaps, TiTiler COG fetches,
 * Terrarium DEM tiles, and PostGIS MVT 3D buildings are never recorded half-loaded:
 *   1. Service pre-check (API /health/ready, /overview, TiTiler /health/ready)
 *   2. Tile cache pre-warm pass (unrecorded, same browser context)
 *   3. Post-action grace delay (>= 350ms + 2x rAF) to close data-map-idle race windows
 *   4. Strict HTTP/tile network drain (0 pending >= 1.8s; retries on tile failure)
 *   5. UI/font readiness + [data-map-idle="true"] + 2-frame pixel-stability check
 *
 * Usage:
 *   pnpm --dir apps/web run video:demo
 *   node apps/web/scripts/record-product-video.mjs --only=03,05
 *   node apps/web/scripts/record-product-video.mjs --assemble-only
 */

import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const WEB_ROOT = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(WEB_ROOT, "..", "..");

const BASE_URL = process.env.VIDEO_BASE_URL ?? "http://127.0.0.1:3000";
const TILER_URL = process.env.VIDEO_TILER_URL ?? "http://127.0.0.1:8081";
const ANALYST_EMAIL = process.env.DEMO_ANALYST_EMAIL ?? "analyst@karawang.local";
const ANALYST_PASSWORD = process.env.DEMO_ANALYST_PASSWORD ?? "KarawangAnalyst#2026";
const AUTHOR_NAME = process.env.VIDEO_AUTHOR_NAME ?? "Singgih Hamdani Ma'ruf";
const WORK_DIR =
  process.env.VIDEO_WORK_DIR ?? path.join(REPO_ROOT, "apps", "web", "test-results", "video-build");
const OUT_FILE =
  process.env.VIDEO_OUT_FILE ??
  path.join(REPO_ROOT, "docs", "demo", "video", "flood-intelligence-demo-1080p.mp4");

const VIEWPORT = { width: 1440, height: 810 };
const DEVICE_SCALE = 1.5; // 2160x1215 supersampled -> downsampled to crisp 1920x1080
const OUT_W = 1920;
const OUT_H = 1080;
const FPS = 30;
const XFADE_SEC = 0.45;
const HEADLESS = process.env.VIDEO_HEADED === "1" ? false : true;

const args = new Set(process.argv.slice(2));
const ASSEMBLE_ONLY = args.has("--assemble-only");
const onlyArg = process.argv.slice(2).find((a) => a.startsWith("--only="));
const ONLY_SCENES = onlyArg
  ? new Set(
      onlyArg
        .slice("--only=".length)
        .split(",")
        .map((s) => s.trim().padStart(2, "0"))
        .filter(Boolean),
    )
  : null;

function shouldRecord(id) {
  return !ASSEMBLE_ONLY && (!ONLY_SCENES || ONLY_SCENES.has(id));
}

const SCENE_META = [
  { id: "00", kind: "card", title: "Intro", durationSec: 5.0 },
  {
    id: "01",
    step: "01 / 10",
    kicker: "Akses & Transparansi",
    title: "Autentikasi sesi lokal & batasan prototype",
    subtitle: "Argon2id · HttpOnly cookie · CSRF · Modal keterbatasan data sejak awal",
  },
  {
    id: "02",
    step: "02 / 10",
    kicker: "Overview Dashboard",
    title: "Ringkasan langsung dari PostGIS",
    subtitle: "KPI utama, 5 desa teratas, antrean review analis, & status kesiapan backend",
  },
  {
    id: "03",
    step: "03 / 10",
    kicker: "Map Explorer 2D",
    title: "9 grup layer vektor, raster COG & metadata",
    subtitle: "Batas admin, DAS Citarum, sungai, titik rawan, HAND, DEM, Sentinel-1, & opasitas",
  },
  {
    id: "04",
    step: "04 / 10",
    kicker: "Navigasi Spasial",
    title: "Peta dasar tanpa API key & pencarian cepat Ctrl+K",
    subtitle: "Beralih Positron ↔ Bright dan lompat langsung ke 309 desa/kelurahan dari PostGIS",
  },
  {
    id: "05",
    step: "05 / 10",
    kicker: "Map Explorer 3D",
    title: "Terrain 3D DEM GLO-30 & konteks hulu–hilir Citarum",
    subtitle: "Exaggeration elevasi, hillshade dinamis, & preset kamera wilayah",
  },
  {
    id: "06",
    step: "06 / 10",
    kicker: "Map Explorer 3D",
    title: "Ekstrusi bangunan 3D & inspeksi fitur",
    subtitle: "Google Open Buildings v3 MVT (default 4,5 m indikatif) · oranye di dalam titik rawan",
  },
  {
    id: "07",
    step: "07 / 10",
    kicker: "Titik Rawan Genangan",
    title: "Pemisahan sawah & bukti transparan E1 / E2 / E3",
    subtitle: "Filter konteks lahan, flag kehati-hatian, indikator fisik, & estimasi paparan",
  },
  {
    id: "08",
    step: "08 / 10",
    kicker: "Verifikasi & Peringkat",
    title: "Review analis ber-audit, peringkat desa & input E2",
    subtitle: "Riwayat review append-only, peringkat tanpa kotak hitam, & presisi lokasi jujur",
  },
  {
    id: "09",
    step: "09 / 10",
    kicker: "Analisis Curah Hujan",
    title: "Arsip CHIRPS V3 lintas sub-DAS & 30 kecamatan",
    subtitle: "Akumulasi 3/7/30 hari, grafik interaktif, & catatan moderasi waduk Citarum",
  },
  {
    id: "10",
    step: "10 / 10",
    kicker: "Tata Kelola Data",
    title: "Katalog QA ber-SHA-256 & gerbang roadmap jujur",
    subtitle: "Dataset non-resmi terkunci internal · modul Phase 5 menunggu data resmi",
  },
  { id: "11", kind: "card", title: "Outro", durationSec: 5.5 },
];

function resolveBrowserChannel() {
  if (process.env.PLAYWRIGHT_CHANNEL) {
    return process.env.PLAYWRIGHT_CHANNEL;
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

function runProcess(cmd, cmdArgs, { label = cmd, silent = false } = {}) {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, cmdArgs, { stdio: ["ignore", "pipe", "pipe"] });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (d) => {
      stdout += d.toString();
    });
    child.stderr.on("data", (d) => {
      stderr += d.toString();
    });
    child.on("error", reject);
    child.on("close", (code) => {
      if (code === 0) {
        if (!silent) {
          console.log(`[OK] ${label}`);
        }
        resolve({ stdout, stderr });
      } else {
        const tail = stderr.split(/\r?\n/).slice(-25).join("\n");
        reject(new Error(`${label} exited with code ${code}:\n${tail}`));
      }
    });
  });
}

function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function fmtConcatPath(p) {
  return p.replaceAll("\\", "/").replaceAll("'", "'\\''");
}

function formatIdInt(n) {
  return new Intl.NumberFormat("id-ID").format(Math.round(n));
}

// ---------------------------------------------------------------------------
// Virtual Cursor + Click Ripple overlay (Playwright hides OS cursor)
// ---------------------------------------------------------------------------

const CURSOR_INIT_SCRIPT = `
(() => {
  if (window.__fipCursorInstalled) return;
  window.__fipCursorInstalled = true;
  const install = () => {
    if (document.getElementById("__fip_cursor")) return;
    const style = document.createElement("style");
    style.id = "__fip_cursor_style";
    style.textContent = \`
      #__fip_cursor {
        position: fixed;
        top: 0; left: 0;
        width: 20px; height: 20px;
        margin-left: -10px; margin-top: -10px;
        border-radius: 9999px;
        background: rgba(37, 99, 235, 0.28);
        border: 2px solid rgba(15, 23, 42, 0.92);
        box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.92), 0 3px 10px rgba(15, 23, 42, 0.35);
        pointer-events: none;
        z-index: 2147483647;
        transform: translate3d(-100px, -100px, 0);
        transition: opacity 160ms ease;
        opacity: 0;
      }
      #__fip_cursor::after {
        content: "";
        position: absolute;
        inset: 6px;
        border-radius: 9999px;
        background: #2563EB;
      }
      .__fip_ripple {
        position: fixed;
        width: 16px; height: 16px;
        margin-left: -8px; margin-top: -8px;
        border-radius: 9999px;
        border: 2.5px solid #2563EB;
        background: rgba(37, 99, 235, 0.16);
        pointer-events: none;
        z-index: 2147483646;
        animation: __fipRippleAnim 420ms ease-out forwards;
      }
      @keyframes __fipRippleAnim {
        0% { transform: scale(0.7); opacity: 0.95; }
        100% { transform: scale(2.8); opacity: 0; }
      }
    \`;
    (document.head || document.documentElement).appendChild(style);
    const dot = document.createElement("div");
    dot.id = "__fip_cursor";
    (document.body || document.documentElement).appendChild(dot);

    window.__fipMoveCursor = (x, y) => {
      const el = document.getElementById("__fip_cursor");
      if (!el) return;
      el.style.opacity = "1";
      el.style.transform = \`translate3d(\${x}px, \${y}px, 0)\`;
    };
    window.__fipHideCursor = () => {
      const el = document.getElementById("__fip_cursor");
      if (el) el.style.opacity = "0";
    };
    window.__fipRipple = (x, y) => {
      const r = document.createElement("div");
      r.className = "__fip_ripple";
      r.style.left = x + "px";
      r.style.top = y + "px";
      document.body.appendChild(r);
      setTimeout(() => r.remove(), 460);
    };
    document.addEventListener("mousemove", (e) => {
      window.__fipMoveCursor?.(e.clientX, e.clientY);
    }, { passive: true });
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", install, { once: true });
  } else {
    install();
  }
})();
`;

let cursorPos = { x: VIEWPORT.width * 0.5, y: VIEWPORT.height * 0.5 };

async function moveCursor(page, x, y, steps = 20, durationMs = 420) {
  const sx = cursorPos.x;
  const sy = cursorPos.y;
  const stepDelay = Math.max(8, Math.floor(durationMs / steps));
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const ease = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
    const cx = sx + (x - sx) * ease;
    const cy = sy + (y - sy) * ease;
    await page.mouse.move(cx, cy);
    await sleep(stepDelay);
  }
  cursorPos = { x, y };
}

async function hideCursor(page) {
  await page.evaluate(() => window.__fipHideCursor?.()).catch(() => {});
}

async function triggerRipple(page, x, y) {
  await page.evaluate(([rx, ry]) => window.__fipRipple?.(rx, ry), [x, y]).catch(() => {});
}

async function smoothClick(
  page,
  locator,
  { pauseBefore = 180, pauseAfter = 240, moveMs = 420 } = {},
) {
  await locator.waitFor({ state: "visible", timeout: 15_000 });
  await locator.scrollIntoViewIfNeeded().catch(() => {});
  const box = await locator.boundingBox();
  if (!box) {
    await locator.click();
    return;
  }
  const tx = box.x + box.width * 0.5;
  const ty = box.y + box.height * 0.5;
  await moveCursor(page, tx, ty, Math.max(12, Math.round(moveMs / 20)), moveMs);
  await sleep(pauseBefore);
  await triggerRipple(page, tx, ty);
  await page.mouse.click(tx, ty);
  await sleep(pauseAfter);
}

async function smoothSelect(page, locator, value, { pauseBefore = 150, pauseAfter = 140 } = {}) {
  await locator.waitFor({ state: "visible", timeout: 15_000 });
  await locator.scrollIntoViewIfNeeded().catch(() => {});
  const box = await locator.boundingBox();
  if (box) {
    const tx = box.x + box.width * 0.5;
    const ty = box.y + box.height * 0.5;
    await moveCursor(page, tx, ty, 16, 360);
    await sleep(pauseBefore);
    await triggerRipple(page, tx, ty);
  }
  await locator.selectOption(value);
  await sleep(pauseAfter);
}

async function smoothType(page, locator, text, { delayMs = 38 } = {}) {
  await smoothClick(page, locator, { pauseBefore: 120, pauseAfter: 120, moveMs: 340 });
  await locator.fill("");
  await page.keyboard.type(text, { delay: delayMs });
  await sleep(160);
}

async function smoothScroll(page, selector, deltaY, durationMs = 1100) {
  await page.evaluate(
    async ({ sel, dy, dur }) => {
      const el = document.querySelector(sel);
      if (!el) return;
      const start = el.scrollTop;
      const t0 = performance.now();
      await new Promise((resolve) => {
        const tick = (now) => {
          const p = Math.min(1, (now - t0) / dur);
          const ease = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
          el.scrollTop = start + dy * ease;
          if (p < 1) {
            requestAnimationFrame(tick);
          } else {
            resolve();
          }
        };
        requestAnimationFrame(tick);
      });
    },
    { sel: selector, dy: deltaY, dur: durationMs },
  );
}

async function smoothScrollTo(page, selector, targetTop, durationMs = 900) {
  const cur = await page.evaluate((sel) => document.querySelector(sel)?.scrollTop ?? 0, selector);
  await smoothScroll(page, selector, targetTop - cur, durationMs);
}

async function smoothMapOrbit(page, dx = 95, dy = -12, steps = 36, durationMs = 1500) {
  const box = await page.locator('div[aria-label="Peta interaktif Karawang"]').boundingBox();
  if (!box) return;
  const cx = box.x + box.width * 0.5;
  const cy = box.y + box.height * 0.52;
  await hideCursor(page);
  await page.mouse.move(cx, cy);
  await page.mouse.down({ button: "right" });
  const stepDelay = Math.max(16, Math.floor(durationMs / steps));
  for (let i = 1; i <= steps; i++) {
    const t = i / steps;
    const ease = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
    await page.mouse.move(cx + dx * ease, cy + dy * ease);
    await hideCursor(page);
    await sleep(stepDelay);
  }
  await page.mouse.up({ button: "right" });
  cursorPos = { x: cx + dx, y: cy + dy };
  await hideCursor(page);
}

// ---------------------------------------------------------------------------
// 5-Layer Network & Map Readiness Gate
// ---------------------------------------------------------------------------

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
      if (errText.includes("ERR_ABORTED")) return;
      if (url.includes("/api/v1/")) {
        this.failedApi.push(`FAILED ${url}: ${errText}`);
      } else if (this.isTileUrl(url)) {
        this.failedTiles.push(`FAILED ${url}: ${errText}`);
      }
    });

    page.on("response", (resp) => {
      const url = resp.url();
      const st = resp.status();
      if (st >= 500 && url.includes("/api/v1/")) {
        this.failedApi.push(`HTTP ${st} ${url}`);
      } else if (st >= 400 && st !== 404 && this.isTileUrl(url)) {
        this.failedTiles.push(`HTTP ${st} ${url}`);
      }
    });
  }

  isTileUrl(url) {
    return (
      url.includes("/tiles/") ||
      url.includes("openfreemap") ||
      url.includes("tile.openstreetmap.org") ||
      url.includes(".pbf")
    );
  }

  shouldTrack(url) {
    return (
      url.startsWith(BASE_URL) ||
      url.includes("tiles.openfreemap.org") ||
      url.includes("tile.openstreetmap.org") ||
      url.includes("fonts.")
    );
  }

  resetTileErrors() {
    this.failedTiles = [];
  }

  async waitForDrain(quietMs = 1800, timeoutMs = 60_000) {
    const start = Date.now();
    while (Date.now() - start < timeoutMs) {
      if (this.pending.size === 0 && Date.now() - this.lastActivityAt >= quietMs) {
        return;
      }
      await sleep(140);
    }
    const sample = Array.from(this.pending)
      .slice(0, 4)
      .map((r) => r.url());
    throw new Error(
      `Network did not drain within ${timeoutMs}ms (pending=${this.pending.size}): ${sample.join(", ")}`,
    );
  }
}

async function graceDelay(page, ms = 420) {
  await sleep(ms);
  await page
    .evaluate(
      () =>
        new Promise((resolve) =>
          requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
        ),
    )
    .catch(() => {});
}

async function waitForUiAndFonts(page, timeoutMs = 30_000) {
  await page.evaluate(async () => {
    await document.fonts.ready;
  });
  await page.waitForFunction(
    () => {
      if (document.querySelectorAll(".animate-spin").length > 0) return false;
      const statuses = Array.from(document.querySelectorAll('[role="status"]'));
      for (const el of statuses) {
        const txt = el.textContent ?? "";
        if (txt.includes("Memuat") || txt.includes("Memeriksa")) return false;
      }
      return true;
    },
    null,
    { timeout: timeoutMs },
  );
}

async function waitForMapReady(
  page,
  tracker,
  { require3d = false, graceMs = 500, quietMs = 1800, checkStability = true, label = "map" } = {},
) {
  const maxAttempts = 2;
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const t0 = performance.now();
    tracker.resetTileErrors();
    await graceDelay(page, graceMs);
    await tracker.waitForDrain(quietMs, 60_000);
    await waitForUiAndFonts(page);

    const canvas = page.locator('div[aria-label="Peta interaktif Karawang"]');
    await canvas.waitFor({ state: "visible", timeout: 25_000 });

    try {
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
        { timeout: 75_000 },
      );
    } catch (err) {
      const st = await page
        .evaluate(() => {
          const el = document.querySelector('div[aria-label="Peta interaktif Karawang"]');
          const cv = el?.querySelector("canvas.maplibregl-canvas");
          return {
            idle: el?.getAttribute("data-map-idle"),
            d3: el?.getAttribute("data-3d-mode"),
            w: cv?.width ?? 0,
            h: cv?.height ?? 0,
          };
        })
        .catch(() => ({}));
      const diagPath = path.join(WORK_DIR, `timeout-${label}.png`);
      await page.screenshot({ path: diagPath }).catch(() => {});
      console.warn(
        `[TIMEOUT ${label}] state=${JSON.stringify(st)} pending=${tracker.pending.size} saved=${diagPath}`,
      );
      throw err;
    }

    // Extra drain after idle in case secondary village/MVT tiles started late
    await tracker.waitForDrain(1000, 30_000);

    if (checkStability) {
      await sleep(600);
      let prev = await canvas.screenshot({ animations: "disabled" });
      let stable = false;
      for (let i = 0; i < 6; i++) {
        await sleep(550);
        const next = await canvas.screenshot({ animations: "disabled" });
        if (prev.equals(next)) {
          stable = true;
          break;
        }
        prev = next;
      }
      if (!stable) {
        console.warn(`[WARN] ${label}: canvas still slightly changing after 6 stability checks`);
      }
    }

    const bodyText = await page.locator("body").innerText();
    for (const forbidden of ["Gagal memuat /api", "Peta WebGL tidak dapat dimuat"]) {
      if (bodyText.includes(forbidden)) {
        throw new Error(`UI error detected at ${label}: "${forbidden}"`);
      }
    }

    if (tracker.failedTiles.length === 0) {
      console.log(`[READY] ${label} (${((performance.now() - t0) / 1000).toFixed(1)}s)`);
      return;
    }

    console.warn(
      `[RETRY ${attempt}/${maxAttempts}] ${label}: ${tracker.failedTiles.length} tile error(s): ${tracker.failedTiles[0]}`,
    );
    if (attempt === maxAttempts) {
      throw new Error(
        `Tile errors persisted at ${label}: ${tracker.failedTiles.slice(0, 5).join("; ")}`,
      );
    }
    await sleep(2000);
  }
}

async function dismiss3dFallbackIfNeeded(page) {
  const overrideBtn = page.getByRole("button", { name: "Tetap coba 3D" });
  if (await overrideBtn.isVisible({ timeout: 1500 }).catch(() => false)) {
    await overrideBtn.click();
    return true;
  }
  return false;
}

async function dismissFallbackBannerIfVisible(page) {
  const closeBtn = page.getByRole("button", { name: "Tutup pemberitahuan fallback 2D" });
  if (await closeBtn.isVisible({ timeout: 800 }).catch(() => false)) {
    await closeBtn.click();
  }
}

// ---------------------------------------------------------------------------
// CDP Screencast Recorder (exact monotonic durations, pause/resume zero-gap)
// ---------------------------------------------------------------------------

class SceneRecorder {
  constructor(page, cdp) {
    this.page = page;
    this.cdp = cdp;
    this.active = false;
    this.sceneDir = null;
    this.frames = [];
    this.frameSeq = 0;
    this.pendingWrites = new Set();
    this.lastTimestampSec = null;
    this.screencastRunning = false;

    this.onFrame = async (event) => {
      const { data, metadata, sessionId } = event;
      try {
        await this.cdp.send("Page.screencastFrameAck", { sessionId });
      } catch {
        // Ignore if session closed
      }
      if (!this.active || !this.sceneDir) return;
      if (this.pendingWrites.size > 16) return; // gentle backpressure

      const nowSec = performance.now() / 1000;
      const idx = ++this.frameSeq;
      const filename = `f_${String(idx).padStart(6, "0")}.jpg`;
      const fullPath = path.join(this.sceneDir, filename);
      const buf = Buffer.from(data, "base64");

      const entry = {
        file: fullPath,
        ts: nowSec,
        metaTs: metadata?.timestamp ?? nowSec,
        duration: 1 / FPS,
      };
      if (this.frames.length > 0 && this.lastTimestampSec !== null) {
        const prev = this.frames[this.frames.length - 1];
        const dt = Math.max(1 / 60, Math.min(8.0, nowSec - this.lastTimestampSec));
        prev.duration = dt;
      }
      this.lastTimestampSec = nowSec;
      this.frames.push(entry);

      const p = fs.promises
        .writeFile(fullPath, buf)
        .catch(() => {})
        .finally(() => this.pendingWrites.delete(p));
      this.pendingWrites.add(p);
    };
  }

  async ensureStarted() {
    if (this.screencastRunning) return;
    this.cdp.on("Page.screencastFrame", this.onFrame);
    await this.cdp.send("Page.startScreencast", {
      format: "jpeg",
      quality: 94,
      maxWidth: OUT_W,
      maxHeight: OUT_H,
      everyNthFrame: 1,
    });
    this.screencastRunning = true;
  }

  async stopScreencast() {
    if (!this.screencastRunning) return;
    this.screencastRunning = false;
    this.cdp.off("Page.screencastFrame", this.onFrame);
    await this.cdp.send("Page.stopScreencast").catch(() => {});
  }

  async beginScene(sceneId) {
    await this.stopScreencast();
    this.sceneDir = path.join(WORK_DIR, "raw", `scene-${sceneId}`);
    fs.rmSync(this.sceneDir, { recursive: true, force: true });
    fs.mkdirSync(this.sceneDir, { recursive: true });
    this.frames = [];
    this.frameSeq = 0;
    this.lastTimestampSec = null;
    this.active = false;
  }

  async resume({ captureAnchor = true } = {}) {
    if (!this.sceneDir) throw new Error("beginScene must be called before resume");
    if (captureAnchor) {
      // Capture anchor BEFORE starting screencast so GPU has zero readback contention.
      const res = await this.cdp.send("Page.captureScreenshot", {
        format: "jpeg",
        quality: 94,
      });
      const idx = ++this.frameSeq;
      const filename = `f_${String(idx).padStart(6, "0")}.jpg`;
      const fullPath = path.join(this.sceneDir, filename);
      await fs.promises.writeFile(fullPath, Buffer.from(res.data, "base64"));
      const nowSec = performance.now() / 1000;
      this.frames.push({ file: fullPath, ts: nowSec, metaTs: nowSec, duration: 1 / FPS });
      this.lastTimestampSec = nowSec;
    } else {
      this.lastTimestampSec = performance.now() / 1000;
    }
    this.active = true;
    await this.ensureStarted();
  }

  async pause() {
    const wasActive = this.active;
    this.active = false;
    if (wasActive && this.frames.length > 0 && this.lastTimestampSec !== null) {
      const nowSec = performance.now() / 1000;
      const prev = this.frames[this.frames.length - 1];
      prev.duration = Math.max(1 / 60, Math.min(8.0, nowSec - this.lastTimestampSec));
    }
    this.lastTimestampSec = null;
    await this.stopScreencast();
    await Promise.all(Array.from(this.pendingWrites));
  }

  async endScene(sceneId) {
    await this.pause();
    if (this.frames.length === 0) {
      throw new Error(`Scene ${sceneId} captured 0 frames`);
    }
    const listPath = path.join(this.sceneDir, "frames.txt");
    const lines = [];
    let totalSec = 0;
    for (const f of this.frames) {
      const dur = Math.max(0.016, f.duration);
      totalSec += dur;
      lines.push(`file '${fmtConcatPath(f.file)}'`);
      lines.push(`duration ${dur.toFixed(4)}`);
    }
    // FFmpeg concat demuxer requires repeating the final file without duration.
    lines.push(`file '${fmtConcatPath(this.frames[this.frames.length - 1].file)}'`);
    fs.writeFileSync(listPath, `${lines.join("\n")}\n`, "utf8");

    const clipDir = path.join(WORK_DIR, "clips");
    fs.mkdirSync(clipDir, { recursive: true });
    const clipPath = path.join(clipDir, `scene-${sceneId}.mp4`);

    await runProcess(
      "ffmpeg",
      [
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        listPath,
        "-vf",
        `scale=${OUT_W}:${OUT_H}:flags=lanczos,fps=${FPS},format=yuv420p`,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        clipPath,
      ],
      {
        label: `Encode scene-${sceneId}.mp4 (${this.frames.length} raw frames, ${totalSec.toFixed(2)}s)`,
      },
    );

    // Save a verification frame from ~25% and ~75% into the recorded scene.
    const verifyDir = path.join(WORK_DIR, "verify");
    fs.mkdirSync(verifyDir, { recursive: true });
    const pick = (frac) => this.frames[Math.min(this.frames.length - 1, Math.floor(this.frames.length * frac))];
    fs.copyFileSync(pick(0.05).file, path.join(verifyDir, `scene-${sceneId}-a.jpg`));
    fs.copyFileSync(pick(0.6).file, path.join(verifyDir, `scene-${sceneId}-b.jpg`));

    this.sceneDir = null;
    this.frames = [];
    return { clipPath, durationSec: totalSec };
  }

  async stop() {
    await this.pause();
    if (this.screencastRunning) {
      await this.cdp.send("Page.stopScreencast").catch(() => {});
      this.cdp.off("Page.screencastFrame", this.onFrame);
      this.screencastRunning = false;
    }
  }
}

// ---------------------------------------------------------------------------
// Intro / Outro Cards & Transparent Lower-Third Overlays (1920x1080 PNG)
// ---------------------------------------------------------------------------

function topoBgSvg(opacity = 0.14) {
  return `
    <svg viewBox="0 0 1920 1080" fill="none" xmlns="http://www.w3.org/2000/svg"
         style="position:absolute;inset:0;width:100%;height:100%;opacity:${opacity};pointer-events:none;">
      <path d="M-120 180C260 60 480 310 880 220C1280 130 1540 20 2040 140" stroke="#7DD3FC" stroke-width="1.6"/>
      <path d="M-120 235C290 120 520 365 920 275C1320 185 1580 75 2040 195" stroke="#7DD3FC" stroke-width="1.4"/>
      <path d="M-120 290C320 180 560 420 960 330C1360 240 1620 130 2040 250" stroke="#7DD3FC" stroke-width="1.1"/>
      <path d="M-140 840C280 740 580 960 1040 870C1460 790 1680 690 2060 800" stroke="#38BDF8" stroke-width="1.6"/>
      <path d="M-140 905C310 805 610 1020 1070 930C1490 850 1710 750 2060 865" stroke="#38BDF8" stroke-width="1.2"/>
      <circle cx="1640" cy="180" r="290" stroke="#38BDF8" stroke-width="1.1"/>
      <circle cx="1640" cy="180" r="215" stroke="#38BDF8" stroke-width="1.1"/>
      <circle cx="1640" cy="180" r="140" stroke="#38BDF8" stroke-width="1.1"/>
    </svg>
  `;
}

async function generateGraphicAssets(browser, stats) {
  const gfxDir = path.join(WORK_DIR, "gfx");
  fs.mkdirSync(gfxDir, { recursive: true });

  const ctx = await browser.newContext({
    viewport: { width: OUT_W, height: OUT_H },
    deviceScaleFactor: 1,
  });
  const page = await ctx.newPage();

  const shot3dPath = path.join(
    REPO_ROOT,
    "docs",
    "product-knowledge",
    "assets",
    "03-map-3d-hotspot-buildings.png",
  );
  const shot2dPath = path.join(
    REPO_ROOT,
    "docs",
    "product-knowledge",
    "assets",
    "02-map-2d-karawang-citarum.png",
  );
  const toDataUri = (p) =>
    fs.existsSync(p) ? `data:image/png;base64,${fs.readFileSync(p).toString("base64")}` : "";
  const hero3dUrl = toDataUri(shot3dPath);
  const hero2dUrl = toDataUri(shot2dPath);

  const baseCss = `
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      width: 1920px; height: 1080px; overflow: hidden;
      font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
      -webkit-font-smoothing: antialiased;
    }
    .card {
      position: relative; width: 1920px; height: 1080px;
      background: radial-gradient(1100px 700px at 82% 20%, rgba(37,99,235,0.28), transparent 62%),
                  radial-gradient(900px 600px at 12% 88%, rgba(14,165,233,0.18), transparent 60%),
                  linear-gradient(135deg, #070D19 0%, #0B1426 52%, #0F1D36 100%);
      color: #F8FAFC;
      padding: 84px 104px 68px;
      display: flex; flex-direction: column; justify-content: space-between;
    }
    .eyebrow {
      display: inline-flex; align-items: center; gap: 12px;
      padding: 10px 20px; border-radius: 999px;
      background: rgba(56, 189, 248, 0.12);
      border: 1px solid rgba(125, 211, 252, 0.28);
      color: #BAE6FD; font-size: 16px; font-weight: 700;
      letter-spacing: 0.12em; text-transform: uppercase;
      width: fit-content;
    }
    .dot {
      width: 10px; height: 10px; border-radius: 999px;
      background: #38BDF8; box-shadow: 0 0 12px #38BDF8;
    }
    .chip-row { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 28px; }
    .chip {
      padding: 10px 18px; border-radius: 10px; font-size: 17px; font-weight: 600;
      background: rgba(255,255,255,0.06); border: 1px solid rgba(148,163,184,0.22);
      color: #E2E8F0;
    }
    .chip-accent {
      background: rgba(37,99,235,0.24); border-color: rgba(96,165,250,0.5); color: #DBEAFE;
    }
    .footer {
      display: flex; align-items: center; justify-content: space-between;
      border-top: 1px solid rgba(148,163,184,0.18);
      padding-top: 24px; font-size: 17px; color: #94A3B8;
    }
    .footer strong { color: #F1F5F9; font-weight: 600; }
    .brand-mark {
      display: inline-block; width: 14px; height: 14px; border-radius: 4px;
      background: linear-gradient(135deg, #38BDF8, #2563EB);
      margin-right: 10px; vertical-align: -2px;
    }
  `;

  // Intro Card
  const introHtml = `
    <!doctype html><html><head><meta charset="utf-8"><style>
      ${baseCss}
      .grid { display: grid; grid-template-columns: 1.02fr 1fr; gap: 64px; align-items: center; flex: 1; }
      h1 { font-size: 80px; line-height: 1.04; font-weight: 800; letter-spacing: -0.03em; margin-top: 28px; }
      h1 span { color: #60A5FA; }
      .lead { margin-top: 26px; font-size: 24px; line-height: 1.5; color: #CBD5E1; max-width: 720px; }
      .lead strong { color: #FFFFFF; font-weight: 600; }
      .metrics { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; margin-top: 40px; max-width: 740px; }
      .mbox {
        background: rgba(15,23,42,0.72); border: 1px solid rgba(148,163,184,0.22);
        border-radius: 14px; padding: 18px 20px;
      }
      .mval { font-size: 34px; font-weight: 800; color: #FFFFFF; font-variant-numeric: tabular-nums; }
      .mlbl { margin-top: 4px; font-size: 14px; color: #94A3B8; line-height: 1.35; }
      .hero-stack { position: relative; height: 590px; }
      .frame {
        position: absolute; border-radius: 16px; overflow: hidden;
        border: 1px solid rgba(148,163,184,0.3);
        box-shadow: 0 32px 70px rgba(0,0,0,0.55);
        background: #0F172A;
      }
      .frame-back { top: 0; right: 0; width: 640px; opacity: 0.78; transform: translate(12px, -10px); }
      .frame-front { bottom: 0; left: 0; width: 760px; }
      .bar {
        height: 30px; background: #1E293B; display: flex; align-items: center;
        gap: 7px; padding: 0 14px; border-bottom: 1px solid rgba(148,163,184,0.18);
      }
      .bd { width: 9px; height: 9px; border-radius: 99px; background: #475569; }
      .bt { margin-left: 10px; font-size: 12px; color: #94A3B8; font-family: ui-monospace, monospace; }
      .frame img { width: 100%; display: block; object-fit: cover; }
    </style></head><body>
      <div class="card">
        ${topoBgSvg(0.16)}
        <div class="grid" style="position:relative;z-index:2;">
          <div>
            <div class="eyebrow"><span class="dot"></span>Geospatial Decision Support · Prototype P5</div>
            <h1>Flood Intelligence<br/><span>Platform</span></h1>
            <p class="lead">
              Platform geospasial <strong>2D &amp; 3D</strong> untuk memetakan <strong>titik rawan genangan</strong>,
              paparan permukiman, dan hidrologi DAS berbasis <strong>bukti transparan (E1/E2/E3)</strong>.
            </p>
            <div class="chip-row">
              <span class="chip chip-accent">Pilot: Kab. Karawang &amp; DAS Citarum</span>
              <span class="chip">Config-Driven Multi-Wilayah</span>
              <span class="chip">Data Nyata Publik</span>
            </div>
            <div class="metrics">
              <div class="mbox">
                <div class="mval">${escapeHtml(stats.datasetsLabel)}</div>
                <div class="mlbl">Dataset terimpor<br/>&amp; teruji QA PostGIS</div>
              </div>
              <div class="mbox">
                <div class="mval">309</div>
                <div class="mlbl">Desa/kelurahan &amp;<br/>10 sub-DAS Citarum</div>
              </div>
              <div class="mbox">
                <div class="mval">${escapeHtml(stats.hotspotsLabel)}</div>
                <div class="mlbl">Titik rawan permukiman<br/>&amp; campuran (aktif)</div>
              </div>
            </div>
          </div>
          <div class="hero-stack">
            ${
              hero2dUrl
                ? `<div class="frame frame-back">
                    <div class="bar"><span class="bd"></span><span class="bd"></span><span class="bd"></span><span class="bt">/map · 2D Karawang &amp; DAS Citarum</span></div>
                    <img src="${hero2dUrl}" style="height:360px;" />
                  </div>`
                : ""
            }
            ${
              hero3dUrl
                ? `<div class="frame frame-front">
                    <div class="bar"><span class="bd"></span><span class="bd"></span><span class="bd"></span><span class="bt">/map?mode=3d · Terrain GLO-30 &amp; Open Buildings</span></div>
                    <img src="${hero3dUrl}" style="height:430px;" />
                  </div>`
                : ""
            }
          </div>
        </div>
        <div class="footer" style="position:relative;z-index:2;">
          <div><span class="brand-mark"></span><strong>Prototype — data non-resmi</strong> · Bukan peta resmi BPBD &amp; bukan peringatan dini</div>
          <div>Demo Fitur Lengkap · <strong>1920×1080</strong></div>
        </div>
      </div>
    </body></html>
  `;
  await page.setContent(introHtml, { waitUntil: "load" });
  const introPng = path.join(gfxDir, "card-00-intro.png");
  await page.screenshot({ path: introPng });

  // Outro Card
  const outroHtml = `
    <!doctype html><html><head><meta charset="utf-8"><style>
      ${baseCss}
      .center {
        position: relative; z-index: 2; flex: 1;
        display: flex; flex-direction: column; justify-content: center; align-items: center; text-align: center;
      }
      h1 { font-size: 68px; font-weight: 800; letter-spacing: -0.03em; margin-top: 26px; line-height: 1.08; }
      h1 span { color: #60A5FA; }
      .sub { margin-top: 22px; font-size: 24px; color: #CBD5E1; max-width: 1220px; line-height: 1.5; }
      .pillars {
        display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px;
        margin-top: 48px; width: 100%; max-width: 1380px; text-align: left;
      }
      .pillar {
        background: rgba(15,23,42,0.72); border: 1px solid rgba(148,163,184,0.22);
        border-radius: 16px; padding: 26px 26px;
      }
      .pt { font-size: 20px; font-weight: 700; color: #FFFFFF; }
      .pd { margin-top: 10px; font-size: 16px; color: #94A3B8; line-height: 1.48; }
      .cta {
        margin-top: 44px; padding: 18px 34px; border-radius: 14px;
        background: rgba(37,99,235,0.22); border: 1px solid rgba(96,165,250,0.45);
        font-size: 19px; color: #E0F2FE;
      }
      .cta strong { color: #FFFFFF; }
    </style></head><body>
      <div class="card">
        ${topoBgSvg(0.16)}
        <div class="center">
          <div class="eyebrow"><span class="dot"></span>Siap Berkolaborasi Menuju Production-Ready Pemda</div>
          <h1>Flood Intelligence <span>Platform</span></h1>
          <p class="sub">
            Dibangun dengan arsitektur terbuka dan siap beradaptasi ke kabupaten, kota, provinsi, maupun DAS lain<br/>
            melalui integrasi data resmi daerah (<strong>BIG · BPBD · BMKG · BBWS · PJT II · BPS</strong>).
          </p>
          <div class="pillars">
            <div class="pillar">
              <div class="pt">Data Nyata &amp; Terlacak</div>
              <div class="pd">Tanpa data sintetis tersembunyi. Setiap dataset memiliki versi, CRS, lisensi, &amp; checksum SHA-256.</div>
            </div>
            <div class="pillar">
              <div class="pt">Tanpa Kotak Hitam</div>
              <div class="pd">Bukti E1/E2/E3, flag kehati-hatian, dan peringkat desa transparan berbasis angka paparan mentah.</div>
            </div>
            <div class="pillar">
              <div class="pt">Human-in-the-Loop</div>
              <div class="pd">Keputusan verifikasi selalu di tangan analis/petugas dengan jejak audit <em>append-only</em>.</div>
            </div>
            <div class="pillar">
              <div class="pt">Multi-Wilayah</div>
              <div class="pd">Konfigurasi wilayah, zona waktu, &amp; proyeksi UTM (EPSG:32748) dapat diganti tanpa tulis ulang kode.</div>
            </div>
          </div>
          <div class="cta">
            <strong>Status: Prototype (Data Non-Resmi · Internal)</strong> — Langkah berikutnya: validasi lapangan &amp; impor data resmi Pemda
          </div>
        </div>
        <div class="footer" style="position:relative;z-index:2;">
          <div><span class="brand-mark"></span><strong>Flood Intelligence Platform</strong> · Pilot Kabupaten Karawang</div>
          <div>Dikembangkan oleh <strong>${escapeHtml(AUTHOR_NAME)}</strong></div>
        </div>
      </div>
    </body></html>
  `;
  await page.setContent(outroHtml, { waitUntil: "load" });
  const outroPng = path.join(gfxDir, "card-11-outro.png");
  await page.screenshot({ path: outroPng });

  // Transparent Lower-Third PNGs for scenes 01..10
  for (const meta of SCENE_META) {
    if (meta.kind === "card") continue;
    const isMap = ["03", "04", "05", "06"].includes(meta.id);
    const ltHtml = `
      <!doctype html><html><head><meta charset="utf-8"><style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        html, body {
          width: 1920px; height: 1080px; overflow: hidden; background: transparent;
          font-family: "Inter", "Segoe UI", system-ui, -apple-system, sans-serif;
          -webkit-font-smoothing: antialiased;
        }
        .wrap {
          position: absolute;
          left: ${isMap ? "64%" : "50%"};
          bottom: 28px;
          transform: translateX(-50%);
          display: flex; align-items: center; gap: 18px;
          padding: 13px 24px 13px 16px;
          border-radius: 14px;
          background: rgba(10, 17, 32, 0.88);
          border: 1px solid rgba(148, 163, 184, 0.34);
          box-shadow: 0 14px 36px rgba(2, 6, 23, 0.45);
          max-width: ${isMap ? "840px" : "1040px"};
          white-space: ${isMap ? "normal" : "nowrap"};
        }
        .badge {
          display: flex; flex-direction: column; align-items: center; justify-content: center;
          padding: 7px 13px; border-radius: 10px;
          background: linear-gradient(135deg, #2563EB, #1D4ED8);
          color: #FFFFFF; font-size: 13px; font-weight: 800;
          letter-spacing: 0.06em; font-variant-numeric: tabular-nums;
          flex-shrink: 0;
        }
        .kicker {
          font-size: 11px; font-weight: 700; text-transform: uppercase;
          letter-spacing: 0.1em; color: #7DD3FC; margin-bottom: 2px;
        }
        .title { font-size: 20px; font-weight: 700; color: #F8FAFC; line-height: 1.2; }
        .sub { font-size: 13.5px; color: #CBD5E1; margin-top: 2px; line-height: 1.25; }
      </style></head><body>
        <div class="wrap">
          <div class="badge">${escapeHtml(meta.step)}</div>
          <div>
            <div class="kicker">${escapeHtml(meta.kicker)}</div>
            <div class="title">${escapeHtml(meta.title)}</div>
            <div class="sub">${escapeHtml(meta.subtitle)}</div>
          </div>
        </div>
      </body></html>
    `;
    await page.setContent(ltHtml, { waitUntil: "load" });
    await page.screenshot({
      path: path.join(gfxDir, `lt-${meta.id}.png`),
      omitBackground: true,
    });
  }

  await ctx.close();
  console.log(`[OK] Generated intro/outro cards & 10 lower-third overlays in ${gfxDir}`);
}

async function encodeStillCard(pngPath, outClip, durationSec) {
  await runProcess(
    "ffmpeg",
    [
      "-y",
      "-loop",
      "1",
      "-framerate",
      String(FPS),
      "-t",
      String(durationSec),
      "-i",
      pngPath,
      "-vf",
      `scale=${OUT_W}:${OUT_H}:flags=lanczos,format=yuv420p`,
      "-c:v",
      "libx264",
      "-preset",
      "medium",
      "-crf",
      "17",
      "-pix_fmt",
      "yuv420p",
      outClip,
    ],
    { label: `Encode ${path.basename(outClip)} (${durationSec}s)` },
  );
}

// ---------------------------------------------------------------------------
// Layer Toggle Helpers
// ---------------------------------------------------------------------------

async function expandLayerGroup(page, groupLabel) {
  const btn = page
    .locator('aside[aria-label="Manajer Layer Peta"] section > button')
    .filter({ hasText: groupLabel })
    .first();
  if ((await btn.count()) === 0) return false;
  await btn.scrollIntoViewIfNeeded().catch(() => {});
  const expanded = await btn.getAttribute("aria-expanded");
  if (expanded !== "true") {
    await smoothClick(page, btn, { pauseBefore: 120, pauseAfter: 180, moveMs: 320 });
  }
  return true;
}

async function getLayerCheckbox(page, labelFragment) {
  const cb = page.locator(
    `aside[aria-label="Manajer Layer Peta"] input[type="checkbox"][aria-label*="${labelFragment}"]:not([disabled])`,
  );
  if ((await cb.count()) === 0) return null;
  return cb.first();
}

async function setLayerCheckedSilent(page, labelFragment, checked, groupLabel = null) {
  if (groupLabel) {
    const btn = page
      .locator('aside[aria-label="Manajer Layer Peta"] section > button')
      .filter({ hasText: groupLabel })
      .first();
    if ((await btn.count()) > 0 && (await btn.getAttribute("aria-expanded")) !== "true") {
      await btn.click();
      await sleep(120);
    }
  }
  const cb = await getLayerCheckbox(page, labelFragment);
  if (!cb) return false;
  const cur = await cb.isChecked();
  if (cur !== checked) {
    await cb.scrollIntoViewIfNeeded().catch(() => {});
    if (checked) await cb.check();
    else await cb.uncheck();
  }
  return true;
}

// ---------------------------------------------------------------------------
// Final FFmpeg Assembly (lower-third fade + xfade transitions + faststart)
// ---------------------------------------------------------------------------

async function probeDuration(filePath) {
  const { stdout } = await runProcess(
    "ffprobe",
    [
      "-v",
      "error",
      "-show_entries",
      "format=duration",
      "-of",
      "default=noprint_wrappers=1:nokey=1",
      filePath,
    ],
    { silent: true },
  );
  return parseFloat(stdout.trim());
}

async function assembleFinalVideo() {
  const clipDir = path.join(WORK_DIR, "clips");
  const gfxDir = path.join(WORK_DIR, "gfx");
  const overlaidDir = path.join(WORK_DIR, "overlaid");
  fs.mkdirSync(overlaidDir, { recursive: true });
  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });

  const introClip = path.join(overlaidDir, "s-00.mp4");
  const outroClip = path.join(overlaidDir, "s-11.mp4");
  await encodeStillCard(path.join(gfxDir, "card-00-intro.png"), introClip, 5.0);
  await encodeStillCard(path.join(gfxDir, "card-11-outro.png"), outroClip, 5.5);

  const ordered = [{ id: "00", file: introClip, dur: await probeDuration(introClip) }];

  for (const meta of SCENE_META) {
    if (meta.kind === "card") continue;
    const srcClip = path.join(clipDir, `scene-${meta.id}.mp4`);
    if (!fs.existsSync(srcClip)) {
      throw new Error(`Missing encoded clip: ${srcClip}`);
    }
    const dur = await probeDuration(srcClip);
    const ltPng = path.join(gfxDir, `lt-${meta.id}.png`);
    const outClip = path.join(overlaidDir, `s-${meta.id}.mp4`);

    const fadeInStart = 0.45;
    const fadeDur = 0.35;
    const showUntil = Math.min(dur - 0.55, 6.2);
    const fadeOutStart = Math.max(fadeInStart + fadeDur + 1.0, showUntil - fadeDur);

    await runProcess(
      "ffmpeg",
      [
        "-y",
        "-i",
        srcClip,
        "-loop",
        "1",
        "-framerate",
        String(FPS),
        "-t",
        dur.toFixed(3),
        "-i",
        ltPng,
        "-filter_complex",
        `[1:v]format=rgba,fade=t=in:st=${fadeInStart}:d=${fadeDur}:alpha=1,fade=t=out:st=${fadeOutStart.toFixed(2)}:d=${fadeDur}:alpha=1[ov];[0:v][ov]overlay=0:0:shortest=1,format=yuv420p[v]`,
        "-map",
        "[v]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        outClip,
      ],
      { label: `Overlay lower-third s-${meta.id}.mp4 (${dur.toFixed(2)}s)` },
    );

    ordered.push({ id: meta.id, file: outClip, dur: await probeDuration(outClip) });
  }

  ordered.push({ id: "11", file: outroClip, dur: await probeDuration(outroClip) });

  // Chain xfade transitions cleanly across all 12 clips
  const inputs = [];
  for (const item of ordered) {
    inputs.push("-i", item.file);
  }

  const filterParts = [];
  let prevLabel = "[0:v]";
  let cumulative = ordered[0].dur;

  for (let i = 1; i < ordered.length; i++) {
    const offset = Math.max(0.1, cumulative - XFADE_SEC);
    const nextLabel = i === ordered.length - 1 ? "[vxf]" : `[x${i}]`;
    filterParts.push(
      `${prevLabel}[${i}:v]xfade=transition=fade:duration=${XFADE_SEC}:offset=${offset.toFixed(3)}${nextLabel}`,
    );
    prevLabel = nextLabel;
    cumulative = offset + ordered[i].dur;
  }

  const fadeOutFinal = Math.max(0.5, cumulative - 0.65);
  filterParts.push(
    `[vxf]fade=t=in:st=0:d=0.45,fade=t=out:st=${fadeOutFinal.toFixed(3)}:d=0.65,scale=in_range=full:out_range=tv,format=yuv420p[vout]`,
  );

  const filterScriptPath = path.join(WORK_DIR, "xfade-filter.txt");
  fs.writeFileSync(filterScriptPath, `${filterParts.join(";\n")}\n`, "utf8");

  await runProcess(
    "ffmpeg",
    [
      "-y",
      ...inputs,
      "-filter_complex_script",
      filterScriptPath,
      "-map",
      "[vout]",
      "-c:v",
      "libx264",
      "-preset",
      "slow",
      "-crf",
      "19",
      "-r",
      String(FPS),
      "-pix_fmt",
      "yuv420p",
      "-movflags",
      "+faststart",
      OUT_FILE,
    ],
    { label: `Stitch final MP4 -> ${path.basename(OUT_FILE)}` },
  );

  const stat = fs.statSync(OUT_FILE);
  const finalDur = await probeDuration(OUT_FILE);
  console.log(
    `\n=== FINAL VIDEO READY ===\nFile: ${OUT_FILE}\nDuration: ${finalDur.toFixed(2)}s\nSize: ${(stat.size / (1024 * 1024)).toFixed(2)} MB\n`,
  );
}

// ---------------------------------------------------------------------------
// Pre-Check & Main Orchestrator
// ---------------------------------------------------------------------------

async function ensureServiceReady() {
  for (const url of [
    `${BASE_URL}/api/v1/health/ready`,
    `${BASE_URL}/overview`,
    `${TILER_URL}/health/ready`,
  ]) {
    const resp = await fetch(url);
    if (!resp.ok) {
      throw new Error(`Pre-check failed for ${url}: HTTP ${resp.status}`);
    }
  }
  console.log("[OK] Pre-check passed (API, Web, TiTiler ready)");
}

async function fetchLiveStats(page) {
  let datasetsLabel = "10/13";
  let hotspotsLabel = "434";
  let topHotspot = null;
  let availableSlugs = new Set();

  try {
    const res = await page.evaluate(async () => {
      const [ovR, hsSumR, hsListR, layersR] = await Promise.all([
        fetch("/api/v1/overview").then((r) => (r.ok ? r.json() : null)),
        fetch("/api/v1/hotspots/summary?include_cropland=true").then((r) => (r.ok ? r.json() : null)),
        fetch("/api/v1/hotspots?land_context=settlement&sort_by=buildings&limit=10").then((r) =>
          r.ok ? r.json() : null,
        ),
        fetch("/api/v1/layers").then((r) => (r.ok ? r.json() : null)),
      ]);
      return { ovR, hsSumR, hsListR, layersR };
    });

    if (res.ovR?.data?.freshness) {
      datasetsLabel = `${res.ovR.data.freshness.available_datasets}/${res.ovR.data.freshness.total_planned_datasets}`;
    }
    if (res.hsSumR?.data?.settlement_and_mixed_active != null) {
      hotspotsLabel = formatIdInt(res.hsSumR.data.settlement_and_mixed_active);
    }
    const list = res.hsListR?.data ?? [];
    topHotspot = list.find((h) => h.hotspot_code === "KRW-HS-0013") ?? list[0] ?? null;
    const layers = res.layersR?.data?.layers ?? [];
    availableSlugs = new Set(
      layers.filter((l) => l.status === "available" || l.status === "stale").map((l) => l.slug),
    );
  } catch (err) {
    console.warn("[WARN] Could not fetch all live stats:", err.message);
  }

  return { datasetsLabel, hotspotsLabel, topHotspot, availableSlugs };
}

async function loginSilently(page, tracker) {
  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
  await page.locator("#email").fill(ANALYST_EMAIL);
  await page.locator("#password").fill(ANALYST_PASSWORD);
  await Promise.all([
    page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 20_000 }),
    page.getByRole("button", { name: /^Masuk$/ }).click(),
  ]);
  await tracker.waitForDrain(800, 30_000);
}

async function main() {
  fs.mkdirSync(WORK_DIR, { recursive: true });

  if (ASSEMBLE_ONLY) {
    await assembleFinalVideo();
    return;
  }

  await ensureServiceReady();

  const channel = resolveBrowserChannel();
  console.log(
    `Launching browser (channel=${channel ?? "bundled"}, headless=${HEADLESS}, viewport=${VIEWPORT.width}x${VIEWPORT.height}@${DEVICE_SCALE}x)`,
  );

  const launchArgs = [
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--enable-gpu-rasterization",
    "--no-sandbox",
    "--disable-background-timer-throttling",
    "--disable-renderer-backgrounding",
    "--disable-backgrounding-occluded-windows",
    "--window-size=1500,940",
    "--window-position=20,20",
  ];
  if (process.platform === "win32" && HEADLESS) {
    launchArgs.push("--use-gl=angle", "--use-angle=d3d11");
  }

  const browser = await chromium.launch({
    channel,
    headless: HEADLESS,
    args: launchArgs,
  });

  const context = await browser.newContext({
    viewport: VIEWPORT,
    deviceScaleFactor: DEVICE_SCALE,
    locale: "id-ID",
    timezoneId: "Asia/Jakarta",
  });
  await context.addInitScript(CURSOR_INIT_SCRIPT);

  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));
  const tracker = new NetworkTracker(page);
  const cdp = await context.newCDPSession(page);
  const rec = new SceneRecorder(page, cdp);

  // Check active WebGL renderer
  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
  const glInfo = await page.evaluate(() => {
    const c = document.createElement("canvas");
    const gl = c.getContext("webgl2") || c.getContext("webgl");
    if (!gl) return { supported: false, renderer: null };
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    return {
      supported: true,
      renderer: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : "unknown",
    };
  });
  console.log(`[INFO] WebGL: supported=${glInfo.supported}, renderer=${glInfo.renderer}`);

  try {
    // -----------------------------------------------------------------------
    // SCENE 01 — Login & Prototype Limitations Modal
    // -----------------------------------------------------------------------
    if (shouldRecord("01")) {
      console.log("\n--- Recording Scene 01: Login & Keterbatasan ---");
      await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
      await waitForUiAndFonts(page);
      await tracker.waitForDrain(900, 30_000);
      await hideCursor(page);

      await rec.beginScene("01");
      await rec.resume();
      await sleep(1200);
      await smoothType(page, page.locator("#email"), ANALYST_EMAIL, { delayMs: 36 });
      await smoothType(page, page.locator("#password"), ANALYST_PASSWORD, { delayMs: 36 });
      await smoothClick(page, page.getByRole("button", { name: /^Masuk$/ }), {
        pauseBefore: 180,
        pauseAfter: 120,
      });
      await rec.pause();

      await page.waitForURL((u) => !u.pathname.startsWith("/login"), { timeout: 25_000 });
      await page.goto(`${BASE_URL}/overview`, { waitUntil: "domcontentloaded" });
      await page.getByText("5 Desa Teratas (Permukiman & Campuran)").waitFor({ state: "visible" });
      await page.getByText("PostGIS").first().waitFor({ state: "visible" });
      await waitForUiAndFonts(page);
      await tracker.waitForDrain(1100, 30_000);

      await rec.resume();
      await sleep(1100);
      await smoothClick(page, page.getByRole("button", { name: "Keterbatasan" }), {
        pauseBefore: 200,
        pauseAfter: 250,
      });
      await page
        .getByRole("dialog", { name: /Ringkasan Keterbatasan Prototype/ })
        .waitFor({ state: "visible" });
      await sleep(3400);
      await smoothClick(page, page.getByRole("button", { name: "Mengerti" }), {
        pauseBefore: 160,
        pauseAfter: 220,
      });
      await sleep(800);
      await rec.endScene("01");
    } else {
      await loginSilently(page, tracker);
    }

    // Fetch live stats + available layer slugs + top hotspot
    const stats = await fetchLiveStats(page);
    console.log(
      `[INFO] Live stats: datasets=${stats.datasetsLabel}, hotspots=${stats.hotspotsLabel}, topHotspot=${stats.topHotspot?.hotspot_code ?? "none"} (${stats.topHotspot?.primary_village ?? ""})`,
    );
    console.log(`[INFO] Available layers (${stats.availableSlugs.size}): ${Array.from(stats.availableSlugs).sort().join(", ")}`);

    // Generate Intro/Outro cards & Lower-Thirds if missing, forced, or full run
    if (
      !ONLY_SCENES ||
      process.env.VIDEO_REGEN_GFX === "1" ||
      !fs.existsSync(path.join(WORK_DIR, "gfx", "card-00-intro.png"))
    ) {
      await generateGraphicAssets(browser, stats);
    }

    // -----------------------------------------------------------------------
    // SCENE 02 — Overview Dashboard
    // -----------------------------------------------------------------------
    if (shouldRecord("02")) {
      console.log("\n--- Recording Scene 02: Overview Dashboard ---");
      if (!page.url().includes("/overview")) {
        await page.goto(`${BASE_URL}/overview`, { waitUntil: "domcontentloaded" });
      }
      await page.getByText("5 Desa Teratas (Permukiman & Campuran)").waitFor({ state: "visible" });
      await page.getByText("PostGIS").first().waitFor({ state: "visible" });
      await smoothScrollTo(page, "#main-content", 0, 50);
      await waitForUiAndFonts(page);
      await tracker.waitForDrain(1000, 30_000);
      await hideCursor(page);

      await rec.beginScene("02");
      await rec.resume();
      await sleep(1800);
      // Gentle sweep across KPI strip
      await moveCursor(page, 420, 290, 18, 420);
      await sleep(500);
      await moveCursor(page, 840, 290, 18, 450);
      await sleep(500);
      await moveCursor(page, 1220, 290, 18, 420);
      await sleep(600);

      // Scroll to Top 5 Villages & Review Queue
      await smoothScrollTo(page, "#main-content", 310, 1100);
      await sleep(1200);
      await moveCursor(page, 520, 440, 16, 400);
      await sleep(1400);
      await moveCursor(page, 1080, 440, 16, 420);
      await sleep(1200);

      // Scroll to Backend Readiness Panel
      await smoothScrollTo(page, "#main-content", 760, 1100);
      await sleep(1000);
      await hideCursor(page);
      await sleep(2400);
      await rec.endScene("02");
    }

    // -----------------------------------------------------------------------
    // PRE-WARM MAP TILE CACHE (unrecorded)
    // -----------------------------------------------------------------------
    const needMap =
      shouldRecord("03") || shouldRecord("04") || shouldRecord("05") || shouldRecord("06");
    if (needMap) {
      console.log("\n--- Pre-warming Map Tiles (unrecorded) ---");
      const base2dLayers = [
        "karawang-admin-boundaries",
        "citarum-hydrological-units",
        "karawang-rivers-osm",
        "karawang-inundation-hotspots",
      ].filter((s) => stats.availableSlugs.has(s));

      await page.goto(`${BASE_URL}/map?layers=${base2dLayers.join(",")}`, {
        waitUntil: "domcontentloaded",
      });
      await page
        .locator('aside input[type="checkbox"]:not([disabled])')
        .first()
        .waitFor({ state: "visible", timeout: 25_000 });
      await dismissFallbackBannerIfVisible(page);
      await waitForMapReady(page, tracker, { label: "prewarm-2d-karawang", checkStability: false });

      if (shouldRecord("04")) {
        await page.locator("#basemap-select").selectOption("openfreemap-bright");
        await waitForMapReady(page, tracker, {
          label: "prewarm-2d-bright",
          graceMs: 700,
          checkStability: false,
        });
        await page.locator("#basemap-select").selectOption("openfreemap-positron");
        await waitForMapReady(page, tracker, {
          label: "prewarm-2d-positron-back",
          graceMs: 700,
          checkStability: false,
        });
      }

      if (shouldRecord("03")) {
        for (const [frag, grp] of [
          ["HAND", "Elevasi & Topografi"],
          ["DEM Elevasi", "Elevasi & Topografi"],
          ["Frekuensi", "Kejadian & Deteksi"],
        ]) {
          const ok = await setLayerCheckedSilent(page, frag, true, grp);
          if (ok) {
            await waitForMapReady(page, tracker, {
              label: `prewarm-raster-${frag}`,
              graceMs: 550,
              checkStability: false,
            });
            await setLayerCheckedSilent(page, frag, false, grp);
            await sleep(250);
          }
        }
      }
      console.log("[OK] 2D tile cache pre-warmed");
    }

    // -----------------------------------------------------------------------
    // SCENE 03 — Map Explorer 2D: Layers, Raster COG, Opacity, Legend, Metadata
    // -----------------------------------------------------------------------
    if (shouldRecord("03")) {
      console.log("\n--- Recording Scene 03: Map Explorer 2D ---");
      const base2dLayers = [
        "karawang-admin-boundaries",
        "citarum-hydrological-units",
        "karawang-rivers-osm",
        "karawang-inundation-hotspots",
      ].filter((s) => stats.availableSlugs.has(s));

      await page.goto(`${BASE_URL}/map?layers=${base2dLayers.join(",")}`, {
        waitUntil: "domcontentloaded",
      });
      await page
        .locator('aside input[type="checkbox"]:not([disabled])')
        .first()
        .waitFor({ state: "visible", timeout: 25_000 });
      await dismissFallbackBannerIfVisible(page);
      await waitForMapReady(page, tracker, { label: "scene03-init" });
      await hideCursor(page);

      await rec.beginScene("03");
      await rec.resume();
      await sleep(2400);

      // Gentle cursor glide to display live coordinates & zoom at bottom-left
      await moveCursor(page, 820, 420, 22, 550);
      await sleep(450);
      await moveCursor(page, 920, 340, 20, 500);
      await sleep(550);

      // Expand Elevasi & Topografi and enable HAND
      await expandLayerGroup(page, "Elevasi & Topografi");
      const handCb = await getLayerCheckbox(page, "HAND");
      if (handCb) {
        await smoothClick(page, handCb, { pauseBefore: 160, pauseAfter: 120 });
        await rec.pause();
        await waitForMapReady(page, tracker, { label: "scene03-hand", graceMs: 600 });
        await rec.resume();
        await sleep(2000);

        // Adjust opacity slider for HAND
        const opSlider = page.locator("#opacity-karawang-hand-merit");
        if (await opSlider.isVisible().catch(() => false)) {
          await smoothClick(page, opSlider, { pauseBefore: 100, pauseAfter: 120, moveMs: 300 });
          await opSlider.fill("95");
          await sleep(650);
          await opSlider.fill("50");
          await sleep(750);
          await opSlider.fill("75");
          await sleep(600);
        }

        // Turn off HAND and turn on DEM Elevasi
        await smoothClick(page, handCb, { pauseBefore: 120, pauseAfter: 120 });
      }

      const demCb = await getLayerCheckbox(page, "DEM Elevasi");
      if (demCb) {
        await smoothClick(page, demCb, { pauseBefore: 120, pauseAfter: 120 });
        await rec.pause();
        await waitForMapReady(page, tracker, { label: "scene03-dem", graceMs: 600 });
        await rec.resume();
        await hideCursor(page);
        await sleep(2400);
        await smoothClick(page, demCb, { pauseBefore: 120, pauseAfter: 120 });
      }

      // Check Sentinel-1 Frequency raster if available
      if (stats.availableSlugs.has("karawang-s1-inundation-frequency")) {
        await expandLayerGroup(page, "Kejadian & Deteksi");
        const s1Cb = await getLayerCheckbox(page, "Frekuensi");
        if (s1Cb) {
          await smoothClick(page, s1Cb, { pauseBefore: 140, pauseAfter: 120 });
          await rec.pause();
          await waitForMapReady(page, tracker, { label: "scene03-s1-freq", graceMs: 600 });
          await rec.resume();
          await hideCursor(page);
          await sleep(2300);
          await smoothClick(page, s1Cb, { pauseBefore: 120, pauseAfter: 120 });
        }
      }

      // Open Metadata panel for Titik Rawan Genangan
      const metaBtn = page
        .locator(
          'aside[aria-label="Manajer Layer Peta"] button[aria-label^="Lihat metadata"][aria-label*="Titik Rawan"]',
        )
        .first();
      const infoFallback = page
        .locator('aside[aria-label="Manajer Layer Peta"] button[aria-label^="Lihat metadata"]')
        .first();
      const targetMeta = (await metaBtn.count()) > 0 ? metaBtn : infoFallback;
      await smoothClick(page, targetMeta, { pauseBefore: 150, pauseAfter: 250 });
      await page
        .getByLabel("Panel Metadata Layer dan Inspector Fitur")
        .waitFor({ state: "visible" });
      await sleep(2000);
      await smoothScroll(
        page,
        'aside[aria-label="Panel Metadata Layer dan Inspector Fitur"] .thin-scrollbar',
        260,
        900,
      );
      await sleep(1900);
      await smoothClick(page, page.getByRole("button", { name: "Tutup panel detail" }), {
        pauseBefore: 120,
        pauseAfter: 200,
      });
      await sleep(500);
      await rec.endScene("03");
    }

    // -----------------------------------------------------------------------
    // SCENE 04 — Basemap Switcher & Ctrl+K Area Command Palette
    // -----------------------------------------------------------------------
    if (shouldRecord("04")) {
      console.log("\n--- Recording Scene 04: Basemap & Ctrl+K ---");
      const layers04 = [
        "karawang-admin-boundaries",
        "karawang-rivers-osm",
        "karawang-inundation-hotspots",
      ].filter((s) => stats.availableSlugs.has(s));

      await page.goto(`${BASE_URL}/map?layers=${layers04.join(",")}`, {
        waitUntil: "domcontentloaded",
      });
      await page
        .locator('aside input[type="checkbox"]:not([disabled])')
        .first()
        .waitFor({ state: "visible", timeout: 25_000 });
      await dismissFallbackBannerIfVisible(page);
      await waitForMapReady(page, tracker, { label: "scene04-init" });
      await hideCursor(page);

      await rec.beginScene("04");
      await rec.resume();
      await sleep(1300);

      // Switch basemap to Bright (Detail)
      const basemapSel = page.locator("#basemap-select");
      await smoothSelect(page, basemapSel, "openfreemap-bright", { pauseAfter: 100 });
      await rec.pause();
      await waitForMapReady(page, tracker, { label: "scene04-bright", graceMs: 750 });
      await rec.resume();
      await hideCursor(page);
      await sleep(2500);

      // Switch back to Positron
      await smoothSelect(page, basemapSel, "openfreemap-positron", { pauseAfter: 100 });
      await rec.pause();
      await waitForMapReady(page, tracker, { label: "scene04-positron", graceMs: 750 });
      await rec.resume();
      await sleep(900);

      // Open Ctrl+K command palette via topbar button
      await smoothClick(page, page.getByRole("button", { name: /Cari wilayah atau halaman/ }), {
        pauseBefore: 150,
        pauseAfter: 250,
      });
      const dialog = page.getByRole("dialog", { name: /Pencarian cepat wilayah/ });
      await dialog.waitFor({ state: "visible" });
      await sleep(500);
      await page.keyboard.type("Karangligar", { delay: 55 });
      const resultItem = dialog
        .locator('[cmdk-item]')
        .filter({ hasText: "Karangligar" })
        .first();
      await resultItem.waitFor({ state: "visible", timeout: 10_000 });
      await sleep(1300);

      await smoothClick(page, resultItem, { pauseBefore: 180, pauseAfter: 120 });
      await rec.pause();
      await waitForMapReady(page, tracker, { label: "scene04-karangligar", graceMs: 900 });
      await rec.resume();
      await hideCursor(page);
      await sleep(2200);

      // Enable critical facilities OSM at village zoom (crisp & readable without cluttering full county)
      await expandLayerGroup(page, "Bangunan, Populasi");
      const facCb = await getLayerCheckbox(page, "Fasilitas Penting");
      if (facCb) {
        await smoothClick(page, facCb, { pauseBefore: 140, pauseAfter: 120 });
        await rec.pause();
        await waitForMapReady(page, tracker, { label: "scene04-facilities", graceMs: 550 });
        await rec.resume();
        await hideCursor(page);
        await sleep(2200);
      }
      await rec.endScene("04");
    }

    // -----------------------------------------------------------------------
    // SCENE 05 — Map Explorer 3D: Terrain GLO-30, Exaggeration & Camera Presets
    // -----------------------------------------------------------------------
    if (shouldRecord("05")) {
      console.log("\n--- Recording Scene 05: Map Explorer 3D Terrain & Presets ---");
      const layers05 = [
        "karawang-admin-boundaries",
        "citarum-hydrological-units",
        "karawang-rivers-osm",
        "karawang-inundation-hotspots",
      ].filter((s) => stats.availableSlugs.has(s));

      await page.goto(`${BASE_URL}/map?layers=${layers05.join(",")}`, {
        waitUntil: "domcontentloaded",
      });
      await page
        .locator('aside input[type="checkbox"]:not([disabled])')
        .first()
        .waitFor({ state: "visible", timeout: 25_000 });
      await waitForMapReady(page, tracker, { label: "scene05-2d-init", checkStability: false });

      // Enable 3D mode (pre-warm all 3 presets silently first)
      const overrode = await dismiss3dFallbackIfNeeded(page);
      if (!overrode) {
        await page.getByRole("button", { name: "3D", exact: true }).click();
      }
      await page.locator("#terrain-exag").waitFor({ state: "visible", timeout: 15_000 });
      await waitForMapReady(page, tracker, {
        label: "scene05-prewarm-3d-karawang",
        require3d: true,
        graceMs: 900,
        checkStability: false,
      });

      for (const preset of ["citarum", "koridor_citarum", "pesisir_utara"]) {
        await page.locator("#camera-preset-select").selectOption(preset);
        await waitForMapReady(page, tracker, {
          label: `scene05-prewarm-3d-${preset}`,
          require3d: true,
          graceMs: 1000,
          checkStability: false,
        });
      }

      // Return to DAS Citarum 3D at 1.5x exaggeration
      await page.locator("#terrain-exag").fill("1.5");
      await page.locator("#camera-preset-select").selectOption("citarum");
      await waitForMapReady(page, tracker, {
        label: "scene05-start-citarum",
        require3d: true,
        graceMs: 1000,
      });
      await hideCursor(page);

      await rec.beginScene("05");
      await rec.resume();
      await sleep(2600);

      // Step terrain exaggeration 1.5 -> 2.0 -> 2.5
      const exag = page.locator("#terrain-exag");
      await smoothClick(page, exag, { pauseBefore: 140, pauseAfter: 100, moveMs: 360 });
      await exag.fill("2");
      await sleep(900);
      await exag.fill("2.5");
      await rec.pause();
      await waitForMapReady(page, tracker, {
        label: "scene05-exag-2.5",
        require3d: true,
        graceMs: 500,
      });
      await rec.resume();
      await hideCursor(page);
      await sleep(2400);

      // Switch preset to Koridor Citarum
      const presetSel = page.locator("#camera-preset-select");
      await smoothSelect(page, presetSel, "koridor_citarum", { pauseAfter: 100 });
      await rec.pause();
      await waitForMapReady(page, tracker, {
        label: "scene05-koridor",
        require3d: true,
        graceMs: 1100,
      });
      await rec.resume();
      await hideCursor(page);
      await sleep(2200);
      // Gentle cinematic 3D orbit
      await smoothMapOrbit(page, 85, -8, 34, 1500);
      await sleep(1800);

      // Switch preset to Pesisir Utara
      await smoothSelect(page, presetSel, "pesisir_utara", { pauseAfter: 100 });
      await rec.pause();
      await waitForMapReady(page, tracker, {
        label: "scene05-pesisir",
        require3d: true,
        graceMs: 1100,
      });
      await rec.resume();
      await hideCursor(page);
      await sleep(2800);
      await rec.endScene("05");
    }

    // -----------------------------------------------------------------------
    // SCENE 06 — Map Explorer 3D: Open Buildings MVT Extrusion & Feature Inspector
    // -----------------------------------------------------------------------
    if (shouldRecord("06")) {
      console.log("\n--- Recording Scene 06: 3D Buildings & Feature Inspector ---");
      if (!stats.topHotspot?.bbox) {
        throw new Error("No settlement hotspot bbox available for Scene 06");
      }
      const [minLon, minLat, maxLon, maxLat] = stats.topHotspot.bbox;
      const focusBbox = [minLon - 0.0014, minLat - 0.0014, maxLon + 0.0014, maxLat + 0.0014].join(
        ",",
      );
      const url06 = `${BASE_URL}/map?bbox=${focusBbox}&mode=3d&layers=karawang-admin-boundaries,karawang-inundation-hotspots,karawang-buildings-openbuildings`;

      await page.goto(url06, { waitUntil: "domcontentloaded" });
      await page
        .locator('aside input[type="checkbox"]:not([disabled])')
        .first()
        .waitFor({ state: "visible", timeout: 25_000 });
      await dismiss3dFallbackIfNeeded(page);
      await waitForMapReady(page, tracker, {
        label: "scene06-buildings-init",
        require3d: true,
        graceMs: 1200,
      });

      // Pre-warm slightly rotated view then return to clean URL so orbit has zero pop-in
      await smoothMapOrbit(page, 95, -10, 12, 350);
      await waitForMapReady(page, tracker, {
        label: "scene06-orbit-prewarm",
        require3d: true,
        graceMs: 600,
        checkStability: false,
      });
      await page.goto(url06, { waitUntil: "domcontentloaded" });
      await page
        .locator('aside input[type="checkbox"]:not([disabled])')
        .first()
        .waitFor({ state: "visible", timeout: 25_000 });
      await dismiss3dFallbackIfNeeded(page);
      await waitForMapReady(page, tracker, {
        label: "scene06-buildings-ready",
        require3d: true,
        graceMs: 1200,
      });
      await hideCursor(page);

      await rec.beginScene("06");
      await rec.resume();
      await sleep(2800);

      // Gentle orbit over 3D buildings & orange hotspot extrusion
      await smoothMapOrbit(page, 95, -10, 38, 1700);
      await sleep(2000);

      // Click map center to inspect hotspot/building feature
      const mapBox = await page.locator('div[aria-label="Peta interaktif Karawang"]').boundingBox();
      if (mapBox) {
        const offsets = [
          [0.5, 0.5],
          [0.48, 0.48],
          [0.52, 0.52],
          [0.5, 0.46],
        ];
        for (const [fx, fy] of offsets) {
          const tx = mapBox.x + mapBox.width * fx;
          const ty = mapBox.y + mapBox.height * fy;
          await moveCursor(page, tx, ty, 18, 420);
          await sleep(160);
          await triggerRipple(page, tx, ty);
          await page.mouse.click(tx, ty);
          await sleep(550);
          const hasPanel = await page
            .getByLabel("Panel Metadata Layer dan Inspector Fitur")
            .isVisible()
            .catch(() => false);
          if (hasPanel) break;
        }
      }

      const panel = page.getByLabel("Panel Metadata Layer dan Inspector Fitur");
      if (await panel.isVisible().catch(() => false)) {
        await sleep(2600);
        const detailLink = panel.getByRole("link", { name: /Buka Detail & Review/ });
        if (await detailLink.isVisible().catch(() => false)) {
          await smoothClick(page, detailLink, { pauseBefore: 220, pauseAfter: 120 });
        } else {
          // If a 3D building extrusion was hit first, scroll briefly to show attributes & notice
          await smoothScroll(
            page,
            'aside[aria-label="Panel Metadata Layer dan Inspector Fitur"] .thin-scrollbar',
            180,
            750,
          );
          await sleep(1800);
        }
      } else {
        await sleep(1500);
      }
      await rec.endScene("06");
    }

    // -----------------------------------------------------------------------
    // SCENE 07 — Hotspots: Filters, E1/E2/E3 Detail & Warning Flags
    // -----------------------------------------------------------------------
    if (shouldRecord("07")) {
      console.log("\n--- Recording Scene 07: Hotspots Filters & Detail ---");
      await page.goto(`${BASE_URL}/hotspots`, { waitUntil: "domcontentloaded" });
      await page.getByText("Permukiman & Campuran (Aktif)").waitFor({ state: "visible" });
      await page.locator("button", { hasText: "KRW-HS-" }).first().waitFor({ state: "visible" });
      await smoothScrollTo(page, "#main-content", 0, 50);
      await waitForUiAndFonts(page);
      await tracker.waitForDrain(1000, 30_000);
      await hideCursor(page);

      await rec.beginScene("07");
      await rec.resume();
      await sleep(2200);

      // Filter: Permukiman saja (>=25%) & sort by buildings
      await smoothSelect(page, page.getByLabel("Filter konteks lahan"), "settlement");
      await sleep(1100);

      await smoothSelect(page, page.getByLabel("Urutkan"), "buildings");
      await sleep(1100);

      // Click KRW-HS-0013 (or top settlement hotspot)
      const targetCode = stats.topHotspot?.hotspot_code ?? "KRW-HS-";
      const hsBtn = page.locator("button", { hasText: targetCode }).first();
      if (await hsBtn.isVisible().catch(() => false)) {
        await smoothClick(page, hsBtn, { pauseBefore: 140, pauseAfter: 200 });
      }
      await page.getByText("Alasan Klasifikasi (Transparan)").waitFor({ state: "visible" });
      await tracker.waitForDrain(600, 15_000);
      await sleep(1800);

      // Scroll down to showcase warning flags, E1 Sentinel-1, E3 physical indicators & Exposure
      await smoothScrollTo(page, "#main-content", 310, 1000);
      await sleep(2600);
      await smoothScrollTo(page, "#main-content", 690, 1100);
      await sleep(2800);
      await smoothScrollTo(page, "#main-content", 1040, 1000);
      await sleep(1800);
      await rec.endScene("07");
    }

    // -----------------------------------------------------------------------
    // SCENE 08 — Audited Analyst Review, Transparent Village Ranking & E2 Form
    // -----------------------------------------------------------------------
    if (shouldRecord("08")) {
      console.log("\n--- Recording Scene 08: Review, Village Ranking & E2 Form ---");
      const targetId = stats.topHotspot?.id;
      const url08 = targetId
        ? `${BASE_URL}/hotspots?selected=${encodeURIComponent(targetId)}`
        : `${BASE_URL}/hotspots`;
      await page.goto(url08, { waitUntil: "domcontentloaded" });
      await page.locator("#review-status-select").waitFor({ state: "visible", timeout: 20_000 });
      await page.locator("#review-status-select").scrollIntoViewIfNeeded();
      await waitForUiAndFonts(page);
      await tracker.waitForDrain(900, 30_000);
      await smoothScroll(page, "#main-content", 120, 100);
      await hideCursor(page);

      await rec.beginScene("08");
      await rec.resume();
      await sleep(1400);

      // Submit audited review (prefer under_review if allowed, otherwise first available transition)
      const statusSel = page.locator("#review-status-select");
      const hasUnderReview =
        (await statusSel.locator('option[value="under_review"]').count()) > 0;
      const nextStatus = hasUnderReview
        ? "under_review"
        : await statusSel.locator("option").first().getAttribute("value");
      if (nextStatus) {
        await smoothSelect(page, statusSel, nextStatus);
      }
      await sleep(450);

      await smoothType(
        page,
        page.locator("#review-reason-input"),
        "Perlu cek lapangan: flag HAND > 10 m, verifikasi atap datar/kolam.",
        { delayMs: 28 },
      );
      await smoothClick(page, page.getByRole("button", { name: "Simpan Keputusan Review" }), {
        pauseBefore: 180,
        pauseAfter: 200,
      });
      await page
        .getByText("Review tersimpan dan tercatat permanen di audit log.")
        .waitFor({ state: "visible", timeout: 15_000 });
      await smoothScroll(page, "#main-content", 210, 750);
      await sleep(2500);

      // Scroll back to top and open Peringkat Desa tab
      await smoothScrollTo(page, "#main-content", 0, 850);
      await smoothClick(page, page.getByRole("tab", { name: /Peringkat Desa/ }), {
        pauseBefore: 140,
        pauseAfter: 200,
      });
      await page.locator("table tbody tr").first().waitFor({ state: "visible" });
      await tracker.waitForDrain(600, 15_000);
      await smoothScrollTo(page, "#main-content", 200, 700);
      await sleep(2000);

      await smoothSelect(page, page.getByLabel("Urutkan peringkat desa"), "population");
      await sleep(1600);
      // Highlight Terbang button
      const firstFly = page.getByRole("link", { name: /^Terbang ke Desa/ }).first();
      if (await firstFly.isVisible().catch(() => false)) {
        const fb = await firstFly.boundingBox();
        if (fb) await moveCursor(page, fb.x + fb.width * 0.5, fb.y + fb.height * 0.5, 16, 400);
        await sleep(1000);
      }

      // Open Kejadian Banjir (E2) tab & show manual form (without submitting dummy data)
      await smoothScrollTo(page, "#main-content", 0, 500);
      await smoothClick(page, page.getByRole("tab", { name: /Kejadian Banjir/ }), {
        pauseBefore: 140,
        pauseAfter: 200,
      });
      await sleep(900);
      const addEventBtn = page.getByRole("button", { name: /Catat Kejadian Baru/ });
      if (await addEventBtn.isVisible().catch(() => false)) {
        await smoothClick(page, addEventBtn, { pauseBefore: 140, pauseAfter: 200 });
        await smoothScrollTo(page, "#main-content", 230, 750);
        await sleep(900);
        const precSel = page.locator("#ev-precision");
        await smoothSelect(page, precSel, "district");
        await sleep(1800);
        await smoothSelect(page, precSel, "exact");
        await sleep(900);
      }
      await rec.endScene("08");
    }

    // -----------------------------------------------------------------------
    // SCENE 09 — Rainfall Analysis (DAS Citarum & 30 Districts)
    // -----------------------------------------------------------------------
    if (shouldRecord("09")) {
      console.log("\n--- Recording Scene 09: Rainfall Analysis ---");
      await page.goto(`${BASE_URL}/rainfall`, { waitUntil: "domcontentloaded" });
      await page
        .getByText("Perbandingan Hulu vs Zona Waduk vs Hilir vs DAS Lokal")
        .waitFor({ state: "visible" });
      await page.locator("main svg").first().waitFor({ state: "visible" });
      await smoothScrollTo(page, "#main-content", 0, 50);
      await waitForUiAndFonts(page);
      await tracker.waitForDrain(1000, 30_000);
      await hideCursor(page);

      await rec.beginScene("09");
      await rec.resume();
      await sleep(2200);

      // Switch to 1 Tahun & toggle 3-day rolling line
      await smoothClick(page, page.getByRole("button", { name: "1 Tahun" }), {
        pauseBefore: 140,
        pauseAfter: 200,
      });
      await tracker.waitForDrain(600, 15_000);
      await sleep(900);

      const cb3d = page.locator("label").filter({ hasText: "Akumulasi 3 hari" }).locator("input");
      await smoothClick(page, cb3d, { pauseBefore: 120, pauseAfter: 180 });
      await sleep(700);

      // Smoothly sweep cursor across SVG chart to demonstrate live readout strip
      const chartSvg = page.locator('svg[aria-label*="Grafik curah hujan"]').first();
      const sbox = await chartSvg.boundingBox();
      if (sbox) {
        const cy = sbox.y + sbox.height * 0.52;
        await moveCursor(page, sbox.x + sbox.width * 0.16, cy, 18, 420);
        await sleep(350);
        await moveCursor(page, sbox.x + sbox.width * 0.42, cy, 24, 650);
        await sleep(450);
        await moveCursor(page, sbox.x + sbox.width * 0.72, cy, 24, 650);
        await sleep(500);
        await moveCursor(page, sbox.x + sbox.width * 0.56, cy, 16, 450);
        await sleep(550);
      }

      // Scroll to upstream vs reservoir vs downstream comparison
      await smoothScrollTo(page, "#main-content", 310, 950);
      await hideCursor(page);
      await sleep(2400);

      // Switch to Kecamatan (30) tab and pick Telukjambe Barat
      await smoothScrollTo(page, "#main-content", 0, 700);
      await smoothClick(page, page.getByRole("button", { name: /^Kecamatan \(/ }), {
        pauseBefore: 140,
        pauseAfter: 220,
      });
      await sleep(700);
      const telukBtn = page.locator("button").filter({ hasText: "Telukjambe Barat" }).first();
      if (await telukBtn.count()) {
        await smoothClick(page, telukBtn, { pauseBefore: 120, pauseAfter: 200 });
      }
      await tracker.waitForDrain(600, 15_000);
      await hideCursor(page);
      await sleep(2400);
      await rec.endScene("09");
    }

    // -----------------------------------------------------------------------
    // SCENE 10 — Data Catalog QA & Honest Roadmap Gate (/forecasting)
    // -----------------------------------------------------------------------
    if (shouldRecord("10")) {
      console.log("\n--- Recording Scene 10: Data Catalog QA & Roadmap Gate ---");
      await page.goto(`${BASE_URL}/data`, { waitUntil: "domcontentloaded" });
      await page.getByText("Sumber Non-resmi (Prototype)").waitFor({ state: "visible" });
      await smoothScrollTo(page, "#main-content", 0, 50);
      await waitForUiAndFonts(page);
      await tracker.waitForDrain(1000, 30_000);
      await hideCursor(page);

      await rec.beginScene("10");
      await rec.resume();
      await sleep(2100);

      // Click a dataset with rich QA (prefer DEM / Open Buildings / HDX)
      const dsCandidates = [
        page.locator("main button[aria-pressed]").filter({ hasText: /DEM|Copernicus/ }).first(),
        page.locator("main button[aria-pressed]").filter({ hasText: /Open Buildings/ }).first(),
        page.locator("main button[aria-pressed]").first(),
      ];
      let chosen = dsCandidates[2];
      for (const c of dsCandidates) {
        if ((await c.count()) > 0 && (await c.isVisible().catch(() => false))) {
          chosen = c;
          break;
        }
      }
      await smoothClick(page, chosen, { pauseBefore: 150, pauseAfter: 200 });
      await page.getByText("Metadata, Versi & Hasil QA").waitFor({ state: "visible" });
      await page.getByText(/Pemeriksaan Kualitas \(\d+\)/).waitFor({ state: "visible" });
      await sleep(2000);

      await smoothScrollTo(page, "#main-content", 460, 1100);
      await sleep(2800);

      // Expand "Rencana Lanjutan" in sidebar and navigate to /forecasting
      const sidebarNav = page.locator('nav[aria-label="Navigasi utama"]').first();
      const laterToggle = sidebarNav.locator("button").filter({ hasText: "Rencana Lanjutan" }).first();
      if ((await laterToggle.count()) > 0) {
        const isExp = await laterToggle.getAttribute("aria-expanded");
        if (isExp !== "true") {
          await smoothClick(page, laterToggle, { pauseBefore: 150, pauseAfter: 250 });
          await sleep(1100);
        }
      }
      await smoothClick(page, sidebarNav.locator('a[href="/forecasting"]').first(), {
        pauseBefore: 160,
        pauseAfter: 160,
      });
      await page
        .getByRole("heading", { name: /Forecasting & Hasil Model/ })
        .waitFor({ state: "visible" });
      await tracker.waitForDrain(600, 15_000);
      await hideCursor(page);
      await sleep(3600);
      await rec.endScene("10");
    }

    if (pageErrors.length > 0) {
      throw new Error(`Page runtime errors: ${pageErrors.join("; ")}`);
    }
    if (tracker.failedApi.length > 0) {
      throw new Error(`API 5xx errors: ${tracker.failedApi.join("; ")}`);
    }
  } finally {
    await rec.stop();
    await context.close();
    await browser.close();
  }

  // Assemble all 12 clips into final 1080p MP4 if all recorded clips are present
  const clipDir = path.join(WORK_DIR, "clips");
  const missing = SCENE_META.filter(
    (m) => m.kind !== "card" && !fs.existsSync(path.join(clipDir, `scene-${m.id}.mp4`)),
  ).map((m) => m.id);
  if (missing.length > 0) {
    console.log(
      `[INFO] Skipping final assembly because clips are missing: ${missing.join(", ")}. Run with --assemble-only once all clips exist.`,
    );
    return;
  }
  await assembleFinalVideo();
}

main().catch((err) => {
  console.error("[FATAL]", err);
  process.exit(1);
});
