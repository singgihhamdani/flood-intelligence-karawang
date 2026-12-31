"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowLeftRight,
  Box,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Crosshair,
  Layers,
  Pause,
  Play,
  RotateCcw,
  Search,
  Waves,
} from "lucide-react";

import { prefersReducedMotion } from "@/features/map/terrain-3d";
import {
  formatAreaHa,
  formatCategoryLabel,
  formatDepthMeters,
  formatEngineLabel,
  formatNumberId,
  formatVelocityMs,
  formatWibDateTime,
  getCalibrationBadgeMeta,
  getHazardBadgeClass,
  resolveScenarioTileLayer,
  type ScenarioDisplayVariable,
  type ScenarioTimeMode,
} from "@/features/scenarios/scenario-helpers";
import {
  useScenarioComparison,
  useScenarioDetail,
  useScenarioPointQuery,
  useScenarios,
} from "@/lib/api/queries";

const ScenarioMap = dynamic(
  () => import("@/features/scenarios/scenario-map").then((m) => m.ScenarioMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[440px] w-full items-center justify-center rounded-lg border border-slate-200 bg-slate-100 text-sm text-slate-600 sm:h-[500px] lg:h-[560px]">
        Memuat kanvas peta hidrodinamika 2D/3D...
      </div>
    ),
  },
);

export function ScenariosPageClient() {
  const scenariosQuery = useScenarios();
  const scenarios = scenariosQuery.data?.items ?? [];

  const [selectedSlug, setSelectedSlug] = useState<string | null>(null);
  const activeSlug = selectedSlug ?? scenarios[0]?.slug ?? null;

  const detailQuery = useScenarioDetail(activeSlug);
  const scenario = detailQuery.data;

  const [timeMode, setTimeMode] = useState<ScenarioTimeMode>("max");
  const [frameIndex, setFrameIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [variable, setVariable] = useState<ScenarioDisplayVariable>("depth");
  const [opacity, setOpacity] = useState(0.8);
  const [is3dMode, setIs3dMode] = useState(false);
  const [webgl3dNotice, setWebgl3dNotice] = useState<string | null>(null);
  const [selectedPoint, setSelectedPoint] = useState<{ lon: number; lat: number } | null>(null);
  const [selectedVillageId, setSelectedVillageId] = useState<string | null>(null);
  const [villageSearch, setVillageSearch] = useState("");
  const [showBannerDetail, setShowBannerDetail] = useState(false);
  const [showMethodDetails, setShowMethodDetails] = useState(false);
  const [resetCounter, setResetCounter] = useState(0);

  // Stop playback when scenario changes or reaches end
  useEffect(() => {
    setIsPlaying(false);
    setFrameIndex(0);
    setTimeMode("max");
    setSelectedPoint(null);
    setSelectedVillageId(null);
  }, [activeSlug]);

  const framesCount = scenario?.frames.length ?? 0;

  useEffect(() => {
    if (!isPlaying || timeMode !== "frame" || framesCount <= 1) {
      return;
    }
    const intervalMs = prefersReducedMotion() ? 1800 : 900;
    const timer = window.setInterval(() => {
      setFrameIndex((prev) => (prev + 1) % framesCount);
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [isPlaying, timeMode, framesCount]);

  const activeFrame =
    timeMode === "frame" && scenario && scenario.frames.length > 0
      ? scenario.frames[Math.min(frameIndex, scenario.frames.length - 1)]
      : null;

  const resolvedTile = useMemo(
    () => resolveScenarioTileLayer(scenario, timeMode, frameIndex, variable),
    [scenario, timeMode, frameIndex, variable],
  );

  const pointQuery = useScenarioPointQuery(
    activeSlug,
    selectedPoint,
    timeMode === "frame" && activeFrame ? activeFrame.frame_index : null,
  );

  // Pair baseline (existing) vs land-use change scenario when >= 2 scenarios exist
  const comparisonPair = useMemo(() => {
    if (scenarios.length < 2) {
      return null;
    }
    const baseline =
      scenarios.find((s) => s.slug === "karawang-sfincs-feb2023-pilot") ??
      scenarios.find((s) => s.scenario_category !== "intervention_test") ??
      scenarios[0];
    if (!baseline) {
      return null;
    }
    const target =
      scenarios.find((s) => s.slug === "karawang-sfincs-feb2023-rtrw2025") ??
      scenarios.find((s) => s.slug !== baseline.slug);
    if (!target || baseline.slug === target.slug) {
      return null;
    }
    return { baselineSlug: baseline.slug, targetSlug: target.slug };
  }, [scenarios]);

  const comparisonQuery = useScenarioComparison(
    comparisonPair?.targetSlug ?? null,
    comparisonPair?.baselineSlug ?? null,
  );
  const comparison = comparisonQuery.data ?? null;

  const filteredVillages = useMemo(() => {
    const list = scenario?.village_impacts ?? [];
    const q = villageSearch.trim().toLowerCase();
    if (!q) {
      return list;
    }
    return list.filter(
      (v) =>
        v.village_name.toLowerCase().includes(q) ||
        (v.district_name ?? "").toLowerCase().includes(q) ||
        v.village_code.toLowerCase().includes(q),
    );
  }, [scenario?.village_impacts, villageSearch]);

  // Loading state (R-27)
  if (scenariosQuery.isLoading) {
    return (
      <div className="mx-auto max-w-[1440px] space-y-4 p-4 sm:p-6">
        <div className="h-7 w-72 animate-pulse rounded bg-slate-200" />
        <div className="h-14 w-full animate-pulse rounded-lg bg-slate-200" />
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
          <div className="h-[520px] animate-pulse rounded-lg bg-slate-200" />
          <div className="h-[520px] animate-pulse rounded-lg bg-slate-200" />
        </div>
      </div>
    );
  }

  // Error state (R-27)
  if (scenariosQuery.isError) {
    return (
      <div className="mx-auto max-w-3xl p-6">
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 p-5 text-rose-950"
        >
          <h1 className="text-base font-semibold">
            Gagal memuat daftar skenario hidrodinamika 2D
          </h1>
          <p className="mt-1 text-sm text-rose-800">
            {scenariosQuery.error instanceof Error
              ? scenariosQuery.error.message
              : "Terjadi kesalahan jaringan saat menghubungi /api/v1/scenarios."}
          </p>
          <button
            type="button"
            onClick={() => void scenariosQuery.refetch()}
            className="mt-4 inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-md bg-rose-700 px-4 py-2 text-sm font-medium text-white hover:bg-rose-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-600 focus-visible:ring-offset-2"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            Muat ulang skenario
          </button>
        </div>
      </div>
    );
  }

  // Honest Empty State (R-27 & R-38)
  if (scenarios.length === 0) {
    return (
      <div className="mx-auto max-w-4xl space-y-5 p-4 sm:p-6">
        <header className="space-y-1">
          <h1 className="text-xl font-bold tracking-tight text-slate-900">
            Simulasi Hidrodinamika 2D/3D (FR-17 Tingkat C)
          </h1>
          <p className="text-sm text-slate-600">
            Penampil kedalaman genangan h(t) dan kecepatan aliran v(t) engine-agnostic (Deltares
            SFINCS dan HEC-RAS 2D).
          </p>
        </header>

        <section className="rounded-lg border border-slate-200 bg-white p-6">
          <div className="flex items-start gap-3">
            <Waves className="mt-0.5 h-5 w-5 shrink-0 text-blue-700" aria-hidden="true" />
            <div className="space-y-3">
              <h2 className="text-base font-semibold text-slate-900">
                Belum ada hasil simulasi hidrodinamika 2D yang diimpor
              </h2>
              <p className="text-sm text-slate-600">
                Platform tidak membuat angka kedalaman sintetis. Jalankan solver Deltares SFINCS
                atau kemas raster GeoTIFF hasil HEC-RAS 2D dari BBWS Citarum, lalu impor melalui
                CLI backend.
              </p>
              <div className="space-y-2 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs font-mono text-slate-800">
                <p>1. Jalankan pilot SFINCS Karawang (100 m):</p>
                <p className="break-all text-blue-800">
                  uv run --project services/api python
                  scripts/hydrodynamic/run_sfincs_karawang_pilot.py
                </p>
                <p className="pt-1">2. Impor manifest COG ke PostGIS &amp; TiTiler:</p>
                <p className="break-all text-blue-800">
                  docker compose exec -T api python -m app.cli import-scenario --manifest
                  /data/inbox/fip_c_karawang_sfincs_feb2023_pilot/manifest.json
                </p>
              </div>
              <button
                type="button"
                onClick={() => void scenariosQuery.refetch()}
                className="inline-flex min-h-11 cursor-pointer items-center gap-2 rounded-md border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-800 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              >
                <RotateCcw className="h-4 w-4" aria-hidden="true" />
                Periksa ulang katalog skenario
              </button>
            </div>
          </div>
        </section>
      </div>
    );
  }

  const calBadge = scenario
    ? getCalibrationBadgeMeta(scenario.calibration_status, scenario.is_operational)
    : null;

  const stats = scenario?.summary_stats ?? {};
  const terrainUrl =
    scenario?.terrain_tile_url ?? scenariosQuery.data?.terrain_tile_url ?? null;

  return (
    <div className="mx-auto max-w-[1440px] space-y-3 p-4 sm:px-6 sm:py-4">
      {/* Compact Balanced Header + Constrained Scenario Selector */}
      <header className="flex flex-col gap-2.5 border-b border-slate-200 pb-3 lg:flex-row lg:items-center lg:justify-between lg:gap-4">
        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-bold tracking-tight text-slate-900 sm:text-xl">
              Simulasi Hidrodinamika 2D/3D
            </h1>
            {scenario && (
              <span className="inline-flex items-center rounded border border-slate-300 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-800">
                {formatEngineLabel(scenario.engine_type)} · {formatNumberId(scenario.grid_resolution_m, 0)} m
              </span>
            )}
            {calBadge && (
              <span
                className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-semibold ${calBadge.className}`}
              >
                {calBadge.label}
              </span>
            )}
          </div>
          <p className="truncate text-xs text-slate-600">
            {scenario
              ? `${formatWibDateTime(scenario.simulation_start)} s.d. ${formatWibDateTime(scenario.simulation_end)} · ${framesCount} langkah waktu (${formatNumberId(scenario.timestep_seconds / 3600, 0)} jam) · EPSG:${scenario.crs_epsg}`
              : "Memuat detail skenario hidrodinamika Kabupaten Karawang..."}
          </p>
        </div>

        <div className="flex w-full shrink-0 items-center gap-2 lg:w-[340px] xl:w-[380px]">
          <label
            htmlFor="scenario-select"
            className="shrink-0 text-xs font-medium text-slate-600 lg:sr-only"
          >
            Skenario
          </label>
          <select
            id="scenario-select"
            name="scenario-select"
            aria-label="Pilih skenario simulasi"
            value={activeSlug ?? ""}
            onChange={(e) => setSelectedSlug(e.target.value)}
            className="min-h-10 w-full min-w-0 cursor-pointer truncate rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 sm:text-sm"
          >
            {scenarios.map((item) => (
              <option key={item.id} value={item.slug}>
                [{formatEngineLabel(item.engine_type)}] {item.title}
              </option>
            ))}
          </select>
        </div>
      </header>

      {/* Compact 1-Row Scientific Honesty Banner with Expandable Full Disclaimer */}
      {scenario && !scenario.is_operational && (
        <div
          role="status"
          className="rounded-lg border border-amber-300 bg-amber-50 px-3.5 py-2 text-amber-950"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 flex-1 items-center gap-2 text-xs">
              <AlertTriangle
                className="h-4 w-4 shrink-0 text-amber-700"
                aria-hidden="true"
              />
              <p className="min-w-0 leading-snug">
                <strong className="font-semibold">Non-operasional ({calBadge?.label}):</strong>{" "}
                simulasi eksplorasi tanpa data debit/TMA resmi BBWS Citarum (D-11/D-20) dan
                penampang tanggul (D-21).
              </p>
            </div>
            <button
              type="button"
              onClick={() => setShowBannerDetail((prev) => !prev)}
              aria-expanded={showBannerDetail}
              className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded px-2 py-1 text-xs font-semibold text-amber-900 hover:bg-amber-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-700"
            >
              {showBannerDetail ? "Tutup detail" : "Lihat detail"}
              {showBannerDetail ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          </div>
          {showBannerDetail && (
            <p className="mt-2 border-t border-amber-200/80 pt-2 text-xs leading-relaxed text-amber-900">
              {scenario.disclaimer}
            </p>
          )}
        </div>
      )}

      {/* Main Asymmetric Workbench: Interactive 2D/3D Canvas (Left) + Inspector & Physical Summary (Right) */}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="space-y-2.5" aria-label="Peta simulasi dan kontrol waktu">
          {/* Interactive Map Controls Bar (1-row on desktop) */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-2">
            {/* Depth vs Velocity Toggle */}
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Variabel raster">
              <button
                type="button"
                onClick={() => setVariable("depth")}
                aria-pressed={variable === "depth"}
                className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 ${
                  variable === "depth"
                    ? "bg-blue-700 text-white"
                    : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                }`}
              >
                <Waves className="h-3.5 w-3.5" aria-hidden="true" />
                Kedalaman (m)
              </button>
              <button
                type="button"
                onClick={() => setVariable("velocity")}
                aria-pressed={variable === "velocity"}
                disabled={!scenario?.max_velocity_tile_url}
                className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50 ${
                  variable === "velocity"
                    ? "bg-blue-700 text-white"
                    : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                }`}
              >
                <Layers className="h-3.5 w-3.5" aria-hidden="true" />
                Kecepatan (m/s)
              </button>
            </div>

            {/* Opacity + 2D/3D Terrain + Reset Extent */}
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1.5">
                <label
                  htmlFor="scenario-opacity"
                  className="text-xs font-medium tabular-nums text-slate-600"
                >
                  Opasitas {Math.round(opacity * 100)}%
                </label>
                <input
                  id="scenario-opacity"
                  name="scenario-opacity"
                  type="range"
                  min={20}
                  max={100}
                  step={5}
                  value={Math.round(opacity * 100)}
                  onChange={(e) => setOpacity(Number(e.target.value) / 100)}
                  className="w-20 cursor-pointer accent-blue-700"
                />
              </div>

              <button
                type="button"
                onClick={() => {
                  setWebgl3dNotice(null);
                  setIs3dMode((prev) => !prev);
                }}
                aria-pressed={is3dMode}
                disabled={!terrainUrl}
                className={`inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50 ${
                  is3dMode
                    ? "bg-slate-900 text-white"
                    : "border border-slate-300 bg-white text-slate-800 hover:bg-slate-50"
                }`}
              >
                <Box className="h-3.5 w-3.5" aria-hidden="true" />
                {is3dMode ? "Mode 3D Aktif" : "Tampilan 3D"}
              </button>

              <button
                type="button"
                onClick={() => {
                  setSelectedVillageId(null);
                  setResetCounter((c) => c + 1);
                }}
                className="inline-flex min-h-9 cursor-pointer items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset Cakupan
              </button>
            </div>
          </div>

          {resolvedTile.fallbackNotice && (
            <p className="rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700">
              {resolvedTile.fallbackNotice}
            </p>
          )}
          {webgl3dNotice && (
            <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
              {webgl3dNotice}
            </p>
          )}

          {/* 2D/3D MapLibre Canvas */}
          <ScenarioMap
            tileUrl={resolvedTile.tileUrl}
            effectiveVariable={resolvedTile.effectiveVariable}
            opacity={opacity}
            bbox={scenario?.bbox_wgs84 ?? null}
            terrainTileUrl={terrainUrl}
            is3dMode={is3dMode}
            on3dFallback={(reason) => {
              setIs3dMode(false);
              setWebgl3dNotice(reason);
            }}
            selectedPoint={selectedPoint}
            onSelectPoint={setSelectedPoint}
            selectedVillageId={selectedVillageId}
            resetCounter={resetCounter}
          />

          {/* Time-Step Playback & Scrubber Bar */}
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5" role="group" aria-label="Mode waktu simulasi">
                <button
                  type="button"
                  onClick={() => {
                    setIsPlaying(false);
                    setTimeMode("max");
                  }}
                  aria-pressed={timeMode === "max"}
                  className={`min-h-10 cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 ${
                    timeMode === "max"
                      ? "bg-blue-700 text-white"
                      : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  Amplop Maksimum
                </button>
                <button
                  type="button"
                  disabled={framesCount === 0}
                  onClick={() => setTimeMode("frame")}
                  aria-pressed={timeMode === "frame"}
                  className={`min-h-10 cursor-pointer rounded-md px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600 disabled:cursor-not-allowed disabled:opacity-50 ${
                    timeMode === "frame"
                      ? "bg-blue-700 text-white"
                      : "border border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  Langkah Waktu ({framesCount} frame)
                </button>
              </div>

              <div className="text-xs tabular-nums text-slate-700">
                {timeMode === "frame" && activeFrame ? (
                  <span>
                    <strong className="text-slate-900">
                      t+{formatNumberId(activeFrame.offset_hours, 0)} jam
                    </strong>{" "}
                    · {formatWibDateTime(activeFrame.step_time)} · Genangan{" "}
                    {formatAreaHa(activeFrame.inundated_area_ha)}
                  </span>
                ) : (
                  <span>
                    <strong className="text-slate-900">{resolvedTile.label}</strong>
                    {scenario
                      ? ` · ${formatWibDateTime(scenario.simulation_start)} s.d. ${formatWibDateTime(scenario.simulation_end)}`
                      : ""}
                  </span>
                )}
              </div>
            </div>

            {timeMode === "frame" && framesCount > 0 && (
              <div className="mt-3 flex items-center gap-3">
                <button
                  type="button"
                  onClick={() => setIsPlaying((p) => !p)}
                  aria-label={isPlaying ? "Jeda animasi langkah waktu" : "Putar animasi langkah waktu"}
                  className="inline-flex min-h-10 min-w-10 cursor-pointer items-center justify-center rounded-md border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
                >
                  {isPlaying ? (
                    <Pause className="h-4 w-4" aria-hidden="true" />
                  ) : (
                    <Play className="h-4 w-4" aria-hidden="true" />
                  )}
                </button>
                <label htmlFor="frame-scrubber" className="sr-only">
                  Geser langkah waktu simulasi
                </label>
                <input
                  id="frame-scrubber"
                  name="frame-scrubber"
                  type="range"
                  min={0}
                  max={Math.max(0, framesCount - 1)}
                  step={1}
                  value={Math.min(frameIndex, Math.max(0, framesCount - 1))}
                  onChange={(e) => {
                    setIsPlaying(false);
                    setFrameIndex(Number(e.target.value));
                  }}
                  className="w-full cursor-pointer accent-blue-700"
                />
                <span className="shrink-0 text-xs font-medium tabular-nums text-slate-600">
                  {frameIndex + 1}/{framesCount}
                </span>
              </div>
            )}
          </div>
        </section>

        {/* Right Context Rail: Click-to-Inspect Readout + Physical Metrics + Method Disclosure */}
        <aside className="space-y-4" aria-label="Inspeksi titik dan ringkasan fisik skenario">
          {/* 1. Point Depth/Velocity Inspector */}
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                <Crosshair className="h-4 w-4 text-blue-700" aria-hidden="true" />
                Inspeksi Titik Peta
              </h2>
              {selectedPoint && (
                <button
                  type="button"
                  onClick={() => setSelectedPoint(null)}
                  className="cursor-pointer text-xs font-medium text-slate-500 hover:text-slate-800"
                >
                  Bersihkan
                </button>
              )}
            </div>

            {!selectedPoint ? (
              <p className="mt-2 text-xs leading-relaxed text-slate-600">
                Klik titik mana pun di peta atau pilih salah satu desa pada tabel dampak di bawah
                untuk membaca kedalaman air h (m), kecepatan aliran v (m/s), dan kelas bahaya
                simulasi langsung dari raster Float32 COG.
              </p>
            ) : pointQuery.isLoading ? (
              <p className="mt-3 text-xs text-slate-600">
                Membaca piksel raster pada koordinat {selectedPoint.lat.toFixed(4)},{" "}
                {selectedPoint.lon.toFixed(4)}...
              </p>
            ) : pointQuery.isError ? (
              <p className="mt-3 text-xs text-rose-700">
                Gagal mengambil nilai titik simulasi. Coba klik lokasi lain di dalam cakupan model.
              </p>
            ) : pointQuery.data ? (
              <div className="mt-3 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs tabular-nums text-slate-600">
                    {pointQuery.data.lat.toFixed(5)}, {pointQuery.data.lon.toFixed(5)}
                  </span>
                  <span
                    className={`rounded border px-2 py-0.5 text-xs font-semibold ${getHazardBadgeClass(
                      pointQuery.data.hazard_class,
                    )}`}
                  >
                    {pointQuery.data.hazard_label}
                  </span>
                </div>

                <dl className="grid grid-cols-2 gap-2 border-y border-slate-100 py-2.5 text-xs">
                  <div>
                    <dt className="text-slate-500">Kedalaman air (h)</dt>
                    <dd className="mt-0.5 text-base font-bold tabular-nums text-slate-900">
                      {pointQuery.data.is_wet
                        ? formatDepthMeters(pointQuery.data.depth_m)
                        : "< 0,05 m (Kering)"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-slate-500">Kecepatan (v)</dt>
                    <dd className="mt-0.5 text-base font-bold tabular-nums text-slate-900">
                      {pointQuery.data.is_wet
                        ? formatVelocityMs(pointQuery.data.velocity_ms)
                        : "-"}
                    </dd>
                  </div>
                  {pointQuery.data.depth_velocity_product !== null && (
                    <div
                      className="col-span-2 pt-1"
                      title="Perkalian kedalaman (m) dan kecepatan arus (m/dtk) untuk menilai risiko orang atau kendaraan terbawa arus."
                    >
                      <dt className="text-slate-500 underline decoration-dotted underline-offset-2">
                        Indeks bahaya arus (h × v)
                      </dt>
                      <dd className="mt-0.5 font-semibold tabular-nums text-slate-800">
                        {formatNumberId(pointQuery.data.depth_velocity_product, 2)} m²/s · Datum{" "}
                        {pointQuery.data.vertical_datum}
                      </dd>
                    </div>
                  )}
                </dl>

                <p className="text-[11px] leading-relaxed text-slate-500">
                  {pointQuery.data.step_time
                    ? `Langkah waktu: ${formatWibDateTime(pointQuery.data.step_time)}. `
                    : "Amplop maksimum seluruh durasi simulasi. "}
                  Status: {pointQuery.data.is_operational ? "Operasional" : "Non-operasional"}.
                </p>
              </div>
            ) : null}
          </div>

          {/* 2. Physical Summary Stats */}
          {scenario && (
            <div className="rounded-lg border border-slate-200 bg-white p-4">
              <h2 className="text-sm font-semibold text-slate-900">
                Ringkasan Fisik Simulasi
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                {formatCategoryLabel(scenario.scenario_category)} · EPSG:{scenario.crs_epsg} ·{" "}
                {scenario.vertical_datum}
              </p>

              <dl className="mt-3 divide-y divide-slate-100 text-xs">
                <div
                  className="flex items-center justify-between py-2"
                  title="Kedalaman air tertinggi pada sel daratan simulasi (termasuk cekungan alur sungai lokal)."
                >
                  <dt className="text-slate-600 underline decoration-dotted underline-offset-2">
                    Kedalaman maksimum
                  </dt>
                  <dd className="font-semibold tabular-nums text-slate-900">
                    {formatDepthMeters(stats.max_depth_m)}
                  </dd>
                </div>
                <div
                  className="flex items-center justify-between py-2"
                  title="Batas kedalaman 95% area tergenang (mengabaikan 5% titik alur terdalam agar gambaran banjir permukiman lebih representatif)."
                >
                  <dt className="text-slate-600 underline decoration-dotted underline-offset-2">
                    Persentil ke-95 (p95)
                  </dt>
                  <dd className="font-semibold tabular-nums text-slate-900">
                    {formatDepthMeters(stats.p95_depth_m)}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2">
                  <dt className="text-slate-600">Luas genangan &gt; 0,10 m</dt>
                  <dd className="font-semibold tabular-nums text-slate-900">
                    {formatAreaHa(stats.inundated_area_ha_gt_010m)}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2">
                  <dt className="text-slate-600">Luas genangan &gt; 0,50 m</dt>
                  <dd className="font-semibold tabular-nums text-slate-900">
                    {formatAreaHa(stats.inundated_area_ha_gt_050m)}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2">
                  <dt className="text-slate-600">Luas genangan &gt; 1,00 m</dt>
                  <dd className="font-semibold tabular-nums text-slate-900">
                    {formatAreaHa(stats.inundated_area_ha_gt_100m)}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2">
                  <dt className="text-slate-600">Kecepatan aliran puncak</dt>
                  <dd className="font-semibold tabular-nums text-slate-900">
                    {formatVelocityMs(stats.peak_velocity_ms)}
                  </dd>
                </div>
                <div className="flex items-center justify-between py-2">
                  <dt className="text-slate-600">Desa terdampak (&gt;= 0,05 m)</dt>
                  <dd className="font-semibold tabular-nums text-slate-900">
                    {scenario.village_impacts.length} desa
                  </dd>
                </div>
              </dl>

              {/* Expandable Boundary Conditions, Assumptions & Limitations */}
              <div className="mt-3 border-t border-slate-200 pt-3">
                <button
                  type="button"
                  onClick={() => setShowMethodDetails((prev) => !prev)}
                  aria-expanded={showMethodDetails}
                  className="flex min-h-10 w-full cursor-pointer items-center justify-between rounded-md px-1 text-left text-xs font-semibold text-blue-700 hover:text-blue-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
                >
                  <span>Kondisi Batas, Asumsi &amp; Keterbatasan</span>
                  {showMethodDetails ? (
                    <ChevronUp className="h-4 w-4 shrink-0" aria-hidden="true" />
                  ) : (
                    <ChevronDown className="h-4 w-4 shrink-0" aria-hidden="true" />
                  )}
                </button>

                {showMethodDetails && (
                  <div className="mt-2 space-y-2.5 text-xs leading-relaxed text-slate-700">
                    <div>
                      <p className="font-semibold text-slate-900">Asumsi pemodelan</p>
                      <p className="mt-0.5">{scenario.assumptions}</p>
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900">Keterbatasan ilmiah</p>
                      <p className="mt-0.5">{scenario.limitations}</p>
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900">Versi mesin solver</p>
                      <p className="mt-0.5 font-mono text-[11px] text-slate-600">
                        {scenario.engine_version}
                      </p>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 3. Exploratory Spatial Validation (POD / FAR / CSI vs Sentinel-1 & BPBD) */}
          {scenario &&
            (() => {
              const vm = scenario.validation_metrics ?? {};
              const s1 =
                typeof vm.sentinel1_spatial === "object" && vm.sentinel1_spatial !== null
                  ? (vm.sentinel1_spatial as Record<string, unknown>)
                  : null;
              const bpbd =
                typeof vm.bpbd_ground_truth === "object" && vm.bpbd_ground_truth !== null
                  ? (vm.bpbd_ground_truth as Record<string, unknown>)
                  : null;
              if (!s1 && !bpbd) {
                return null;
              }
              const pct = (v: unknown) =>
                typeof v === "number" ? `${formatNumberId(v * 100, 1)}%` : "-";
              return (
                <div className="rounded-lg border border-slate-200 bg-white p-4">
                  <div className="flex items-center gap-1.5">
                    <CheckCircle2 className="h-4 w-4 text-teal-700" aria-hidden="true" />
                    <h2 className="text-sm font-semibold text-slate-900">
                      Evaluasi Validasi Spasial (Eksploratif)
                    </h2>
                  </div>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    Kesesuaian pola genangan model terhadap arsip Sentinel-1 10 m dan survei BPBD.
                  </p>

                  {s1 && (
                    <div className="mt-3 grid grid-cols-3 gap-2 text-center">
                      <div
                        className="rounded-md bg-slate-50 p-2"
                        title="POD (Probability of Detection / Hit Rate): persentase area genangan Sentinel-1 yang berhasil tertangkap oleh model 2D."
                      >
                        <div className="text-[10px] font-medium text-slate-500 underline decoration-dotted underline-offset-2">
                          POD (Hit)
                        </div>
                        <div className="mt-0.5 text-sm font-bold tabular-nums text-slate-900">
                          {pct(s1.pod_hit_rate)}
                        </div>
                      </div>
                      <div
                        className="rounded-md bg-slate-50 p-2"
                        title="FAR (False Alarm Ratio): proporsi sel basah model yang tidak tercatat sebagai genangan terbuka pada arsip Sentinel-1."
                      >
                        <div className="text-[10px] font-medium text-slate-500 underline decoration-dotted underline-offset-2">
                          FAR
                        </div>
                        <div className="mt-0.5 text-sm font-bold tabular-nums text-slate-900">
                          {pct(s1.far_false_alarm_ratio)}
                        </div>
                      </div>
                      <div
                        className="rounded-md bg-slate-50 p-2"
                        title="CSI (Critical Success Index): rasio irisan tepat H / (H + M + F) yang menilai kecocokan spasial sekaligus menghukum false alarm."
                      >
                        <div className="text-[10px] font-medium text-slate-500 underline decoration-dotted underline-offset-2">
                          CSI
                        </div>
                        <div className="mt-0.5 text-sm font-bold tabular-nums text-teal-800">
                          {pct(s1.csi_critical_success_index)}
                        </div>
                      </div>
                    </div>
                  )}

                  {bpbd && (
                    <dl className="mt-3 divide-y divide-slate-100 border-t border-slate-100 pt-2 text-xs">
                      <div className="flex items-center justify-between py-1.5">
                        <dt className="text-slate-600">Titik GPS BPBD tercakup (&le;250 m)</dt>
                        <dd className="font-semibold tabular-nums text-slate-900">
                          {String(bpbd.exact_gps_points_hit_250m ?? "-")}/
                          {String(bpbd.exact_gps_points_total ?? "-")} (
                          {pct(bpbd.exact_gps_hit_rate)})
                        </dd>
                      </div>
                      <div className="flex items-center justify-between py-1.5">
                        <dt className="text-slate-600">Desa banjir BPBD terverifikasi</dt>
                        <dd className="font-semibold tabular-nums text-slate-900">
                          {String(bpbd.bpbd_verified_villages_hit ?? "-")}/
                          {String(bpbd.bpbd_verified_villages_total ?? "-")} (
                          {pct(bpbd.bpbd_village_hit_rate)})
                        </dd>
                      </div>
                    </dl>
                  )}
                </div>
              );
            })()}
        </aside>
      </div>

      {/* Land-Use Change What-If Comparison Panel (Baseline vs RTRW 2025 SCS-CN) */}
      {comparison && (
        <section
          aria-label="Komparasi dampak alih fungsi lahan"
          className="rounded-lg border border-slate-200 bg-white p-4"
        >
          <div className="flex flex-col gap-2 border-b border-slate-200 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex items-center gap-2">
                <ArrowLeftRight className="h-4 w-4 text-blue-700" aria-hidden="true" />
                <h2 className="text-sm font-semibold text-slate-900">
                  Komparasi Dampak Alih Fungsi Lahan (Eksisting vs RTRW 2025 · SCS Curve Number)
                </h2>
              </div>
              <p className="mt-0.5 text-xs text-slate-600">
                Membandingkan hujan Februari 2023 yang identik pada tutupan lahan eksisting
                (WorldCover) vs skenario terbangun penuh zona permukiman &amp; industri RTRW 2025 di
                atas tanah OpenLandMap USDA (HSG C-D).
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                onClick={() => setSelectedSlug(comparison.baseline_slug)}
                className={`min-h-9 cursor-pointer rounded-md px-2.5 py-1 text-xs font-semibold transition-colors ${
                  activeSlug === comparison.baseline_slug
                    ? "bg-blue-700 text-white"
                    : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                Lihat Eksisting
              </button>
              <button
                type="button"
                onClick={() => setSelectedSlug(comparison.target_slug)}
                className={`min-h-9 cursor-pointer rounded-md px-2.5 py-1 text-xs font-semibold transition-colors ${
                  activeSlug === comparison.target_slug
                    ? "bg-blue-700 text-white"
                    : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                }`}
              >
                Lihat RTRW 2025
              </button>
            </div>
          </div>

          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
              <div className="text-[11px] font-medium text-slate-600">
                Zona Konversi ke Terbangun (RTRW)
              </div>
              <div className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                {typeof comparison.landuse_change_summary.converted_to_builtup_ha === "number"
                  ? `${formatNumberId(comparison.landuse_change_summary.converted_to_builtup_ha, 0)} ha`
                  : "-"}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                Retensi tanah zona konversi turun{" "}
                {typeof comparison.landuse_change_summary
                  .smax_retention_drop_in_converted_zone_pct === "number"
                  ? `${formatNumberId(comparison.landuse_change_summary.smax_retention_drop_in_converted_zone_pct, 1)}%`
                  : "-"}
              </div>
            </div>

            <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
              <div className="text-[11px] font-medium text-slate-600">
                Rata-rata SCS Curve Number (CN)
              </div>
              <div className="mt-1 text-lg font-bold tabular-nums text-slate-900">
                {comparison.baseline_mean_cn !== null && comparison.target_mean_cn !== null
                  ? `${formatNumberId(comparison.baseline_mean_cn, 2)} -> ${formatNumberId(comparison.target_mean_cn, 2)}`
                  : "-"}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                Simpanan tanah S_max:{" "}
                {comparison.baseline_mean_smax_mm !== null &&
                comparison.target_mean_smax_mm !== null
                  ? `${formatNumberId(comparison.baseline_mean_smax_mm, 1)} -> ${formatNumberId(comparison.target_mean_smax_mm, 1)} mm`
                  : "-"}
              </div>
            </div>

            <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
              <div className="text-[11px] font-medium text-slate-600">
                Selisih Luas Genangan (&gt; 0,10 m)
              </div>
              <div
                className={`mt-1 text-lg font-bold tabular-nums ${
                  comparison.delta_area_ha_gt_010m > 0 ? "text-amber-800" : "text-slate-900"
                }`}
              >
                {comparison.delta_area_ha_gt_010m >= 0 ? "+" : ""}
                {formatNumberId(comparison.delta_area_ha_gt_010m, 1)} ha
                {comparison.delta_area_pct_gt_010m !== null && (
                  <span className="ml-1 text-xs font-semibold">
                    ({comparison.delta_area_pct_gt_010m >= 0 ? "+" : ""}
                    {formatNumberId(comparison.delta_area_pct_gt_010m, 1)}%)
                  </span>
                )}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                {formatNumberId(comparison.baseline_area_ha_gt_010m, 0)} ha -&gt;{" "}
                {formatNumberId(comparison.target_area_ha_gt_010m, 0)} ha
              </div>
            </div>

            <div className="rounded-md border border-slate-200 bg-slate-50/70 p-3">
              <div className="text-[11px] font-medium text-slate-600">
                Selisih Genangan Dalam (&gt; 0,50 m)
              </div>
              <div
                className={`mt-1 text-lg font-bold tabular-nums ${
                  comparison.delta_area_ha_gt_050m > 0 ? "text-rose-700" : "text-slate-900"
                }`}
              >
                {comparison.delta_area_ha_gt_050m >= 0 ? "+" : ""}
                {formatNumberId(comparison.delta_area_ha_gt_050m, 1)} ha
                {comparison.delta_area_pct_gt_050m !== null && (
                  <span className="ml-1 text-xs font-semibold">
                    ({comparison.delta_area_pct_gt_050m >= 0 ? "+" : ""}
                    {formatNumberId(comparison.delta_area_pct_gt_050m, 1)}%)
                  </span>
                )}
              </div>
              <div className="mt-0.5 text-[11px] text-slate-500">
                {comparison.villages_increased_count} desa mengalami kenaikan genangan
              </div>
            </div>
          </div>

          {comparison.villages.filter((v) => v.delta_area_ha_gt_010m > 0).length > 0 && (
            <div className="mt-4 overflow-x-auto">
              <h3 className="mb-2 text-xs font-semibold text-slate-800">
                Desa dengan Tambahan Luas Genangan Terbesar Akibat Alih Fungsi Lahan (Top 8)
              </h3>
              <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                    <th className="px-3 py-2 font-semibold">Desa / Kelurahan</th>
                    <th className="px-3 py-2 font-semibold">Kecamatan</th>
                    <th className="px-3 py-2 text-right font-semibold">Eksisting &gt;0,10 m</th>
                    <th className="px-3 py-2 text-right font-semibold">RTRW 2025 &gt;0,10 m</th>
                    <th className="px-3 py-2 text-right font-semibold">Selisih (&Delta; ha)</th>
                    <th className="px-3 py-2 text-right font-semibold">Selisih Maks (&Delta; m)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {comparison.villages
                    .filter((v) => v.delta_area_ha_gt_010m > 0)
                    .slice(0, 8)
                    .map((row) => (
                      <tr key={row.area_id} className="hover:bg-blue-50/50">
                        <td className="px-3 py-2 font-medium">
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedSlug(comparison.target_slug);
                              setSelectedVillageId(row.area_id);
                              if (row.peak_lon !== null && row.peak_lat !== null) {
                                setSelectedPoint({ lon: row.peak_lon, lat: row.peak_lat });
                              }
                            }}
                            className="cursor-pointer font-semibold text-blue-700 hover:underline"
                          >
                            {row.village_name}
                          </button>
                        </td>
                        <td className="px-3 py-2 text-slate-600">{row.district_name ?? "-"}</td>
                        <td className="px-3 py-2 text-right tabular-nums text-slate-700">
                          {formatNumberId(row.baseline_area_ha_gt_010m, 1)} ha
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums font-medium text-slate-900">
                          {formatNumberId(row.target_area_ha_gt_010m, 1)} ha
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums font-semibold text-amber-800">
                          +{formatNumberId(row.delta_area_ha_gt_010m, 1)} ha
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums text-slate-800">
                          {row.delta_max_depth_m >= 0 ? "+" : ""}
                          {formatNumberId(row.delta_max_depth_m, 2)} m
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Lower Full-Width Table: Simulated Inundation Impact by Village */}
      {scenario && (
        <section className="rounded-lg border border-slate-200 bg-white">
          <div className="flex flex-col gap-3 border-b border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Estimasi Luas Genangan Simulasi per Desa (Karawang)
              </h2>
              <p className="text-xs text-slate-500">
                Diurutkan dari luas genangan terdalam (&gt; 0,50 m). Klik baris desa untuk memfokuskan
                peta dan membaca kedalaman di pusat desa.
              </p>
            </div>

            <div className="relative w-full sm:w-64">
              <Search
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <label htmlFor="village-impact-search" className="sr-only">
                Cari desa atau kecamatan
              </label>
              <input
                id="village-impact-search"
                name="village-impact-search"
                type="search"
                value={villageSearch}
                onChange={(e) => setVillageSearch(e.target.value)}
                placeholder="Cari desa atau kecamatan..."
                className="min-h-10 w-full rounded-md border border-slate-300 bg-white py-1.5 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
              />
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-slate-600">
                  <th scope="col" className="px-4 py-2.5 font-semibold">
                    Desa / Kelurahan
                  </th>
                  <th scope="col" className="px-4 py-2.5 font-semibold">
                    Kecamatan
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-semibold">
                    &gt; 0,10 m (ha)
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-semibold">
                    &gt; 0,50 m (ha)
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-semibold">
                    &gt; 1,00 m (ha)
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-semibold">
                    Kedalaman Maks
                  </th>
                  <th scope="col" className="px-4 py-2.5 text-right font-semibold">
                    Kecepatan Puncak
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredVillages.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-500">
                      Tidak ada desa yang cocok dengan kata kunci &ldquo;{villageSearch}&rdquo;.
                    </td>
                  </tr>
                ) : (
                  filteredVillages.slice(0, 40).map((row) => {
                    const isSelected = selectedVillageId === row.area_id;
                    return (
                      <tr
                        key={row.area_id}
                        className={`transition-colors hover:bg-blue-50/60 ${
                          isSelected ? "bg-blue-50" : ""
                        }`}
                      >
                        <td className="px-4 py-2.5 font-medium text-slate-900">
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedVillageId(row.area_id);
                              if (
                                typeof row.peak_lon === "number" &&
                                typeof row.peak_lat === "number"
                              ) {
                                setSelectedPoint({ lon: row.peak_lon, lat: row.peak_lat });
                              }
                            }}
                            className="cursor-pointer text-left font-semibold text-blue-700 hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-600"
                          >
                            {row.village_name}
                          </button>
                        </td>
                        <td className="px-4 py-2.5 text-slate-600">
                          {row.district_name ?? "-"}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-slate-800">
                          {formatNumberId(row.inundated_area_ha_gt_010m, 1)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-semibold tabular-nums text-slate-900">
                          {formatNumberId(row.inundated_area_ha_gt_050m, 1)}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-slate-800">
                          {formatNumberId(row.inundated_area_ha_gt_100m, 1)}
                        </td>
                        <td className="px-4 py-2.5 text-right font-semibold tabular-nums text-slate-900">
                          {formatDepthMeters(row.max_depth_m)}
                        </td>
                        <td className="px-4 py-2.5 text-right tabular-nums text-slate-700">
                          {formatVelocityMs(row.peak_velocity_ms)}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}
