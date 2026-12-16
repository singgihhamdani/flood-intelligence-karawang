import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const webRoot = path.resolve(__dirname, "..");
const srcWorker = path.join(
  webRoot,
  "node_modules",
  "maplibre-gl",
  "dist",
  "maplibre-gl-worker.mjs",
);
const publicDir = path.join(webRoot, "public");
const destWorker = path.join(publicDir, "maplibre-gl-worker.mjs");

if (!existsSync(srcWorker)) {
  console.error(`[sync-maplibre-worker] Source worker not found: ${srcWorker}`);
  process.exit(1);
}

mkdirSync(publicDir, { recursive: true });
copyFileSync(srcWorker, destWorker);
console.log(`[sync-maplibre-worker] Copied ${path.relative(webRoot, destWorker)}`);
