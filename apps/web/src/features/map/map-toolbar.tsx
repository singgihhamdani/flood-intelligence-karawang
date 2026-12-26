"use client";

import {
  AlertTriangle,
  Box,
  Building2,
  Compass,
  Droplets,
  History,
  Info,
  Layers,
  Map as MapIcon,
  MapPinPlus,
  Mountain,
  PanelLeftOpen,
  PanelRightOpen,
  RotateCcw,
  X,
} from "lucide-react";

import { BASEMAP_OPTIONS } from "@/features/map/basemaps";
import {
  CAMERA_FOCUS_PRESETS,
  DEFAULT_CITARUM_BBOX,
  DEFAULT_KARAWANG_BBOX,
  getCameraFocusPreset,
} from "@/features/map/terrain-3d";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/lib/api/queries";
import type { RegionCurrent } from "@/lib/api/types";
import { useMapStore, type BasemapId, type CameraPresetId } from "@/stores/map-store";

interface MapToolbarProps {
  region: RegionCurrent | undefined;
}

export function MapToolbar({ region }: MapToolbarProps) {
  const { data: user } = useCurrentUser();
  const canManageData = Boolean(user?.permissions.includes("manage_data"));
  const canManageEvents = Boolean(user?.permissions.includes("manage_events"));

  const basemapId = useMapStore((s) => s.basemapId);
  const is3dMode = useMapStore((s) => s.is3dMode);
  const activePreset = useMapStore((s) => s.activePreset);
  const terrainExaggeration = useMapStore((s) => s.terrainExaggeration);
  const show3dBuildings = useMapStore((s) => s.show3dBuildings);
  const webglSupported = useMapStore((s) => s.webglSupported);
  const webgl3dFallbackReason = useMapStore((s) => s.webgl3dFallbackReason);
  const webgl3dBannerDismissed = useMapStore((s) => s.webgl3dBannerDismissed);
  const leftPanelOpen = useMapStore((s) => s.leftPanelOpen);
  const rightPanelOpen = useMapStore((s) => s.rightPanelOpen);
  const mapInteractionMode = useMapStore((s) => s.mapInteractionMode);
  const replayActive = useMapStore((s) => s.replayActive);

  const setBasemap = useMapStore((s) => s.setBasemap);
  const set3dMode = useMapStore((s) => s.set3dMode);
  const setTerrainExaggeration = useMapStore((s) => s.setTerrainExaggeration);
  const setShow3dBuildings = useMapStore((s) => s.setShow3dBuildings);
  const allowWebgl3dOverride = useMapStore((s) => s.allowWebgl3dOverride);
  const dismissWebgl3dBanner = useMapStore((s) => s.dismissWebgl3dBanner);
  const setLeftPanelOpen = useMapStore((s) => s.setLeftPanelOpen);
  const setRightPanelOpen = useMapStore((s) => s.setRightPanelOpen);
  const requestView = useMapStore((s) => s.requestView);
  const startCreateFacility = useMapStore((s) => s.startCreateFacility);
  const startCreateFloodEvent = useMapStore((s) => s.startCreateFloodEvent);
  const cancelMapInteraction = useMapStore((s) => s.cancelMapInteraction);
  const openReplay = useMapStore((s) => s.openReplay);
  const closeReplay = useMapStore((s) => s.closeReplay);

  const karawangBbox: [number, number, number, number] =
    region?.default_view.bbox ?? DEFAULT_KARAWANG_BBOX;
  const hydroBbox: [number, number, number, number] =
    region?.hydro_view.bbox ?? DEFAULT_CITARUM_BBOX;

  const handlePresetChange = (presetId: CameraPresetId) => {
    if (presetId === "oblique") {
      if (!webglSupported) {
        return;
      }
      set3dMode(true, { fromUser: true });
      requestView({ pitch: 54, bearing: -18, label: "Sudut miring (3D)" }, "oblique");
      return;
    }
    if (presetId === "topdown") {
      if (is3dMode) {
        set3dMode(false, { fromUser: true });
      } else {
        requestView({ pitch: 0, bearing: 0, label: "Dari atas (top-down)" }, "topdown");
      }
      return;
    }

    const focus = getCameraFocusPreset(presetId);
    if (!focus) {
      return;
    }
    const resolvedBbox =
      focus.usesRegionBbox === "default"
        ? karawangBbox
        : focus.usesRegionBbox === "hydro"
          ? hydroBbox
          : focus.bbox;
    requestView(
      {
        bbox: resolvedBbox,
        pitch: is3dMode ? focus.pitch3d : 0,
        bearing: is3dMode ? focus.bearing3d : 0,
        label: focus.label,
      },
      focus.id,
    );
  };

  return (
    <div className="pointer-events-none absolute inset-x-3 top-3 z-20 flex flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="pointer-events-auto flex flex-wrap items-center gap-1 rounded-lg border border-border/90 bg-background/95 p-1 shadow-sm backdrop-blur-sm">
          {!leftPanelOpen && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 gap-1.5 px-2 text-xs"
              onClick={() => setLeftPanelOpen(true)}
              title="Tampilkan panel layer"
            >
              <PanelLeftOpen className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
              <Layers className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Layer</span>
            </Button>
          )}

          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-7 w-7 text-muted-foreground hover:text-foreground"
            onClick={() => handlePresetChange("karawang")}
            aria-label="Reset cakupan peta ke Kabupaten Karawang"
            title={region?.default_view.note ?? "Reset ke cakupan Kabupaten Karawang"}
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>

          <div className="flex items-center gap-1 pl-0.5">
            <Compass className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
            <label htmlFor="camera-preset-select" className="sr-only">
              Preset kamera peta
            </label>
            <select
              id="camera-preset-select"
              value={activePreset}
              onChange={(e) => handlePresetChange(e.target.value as CameraPresetId)}
              className="h-7 cursor-pointer rounded bg-transparent px-1 text-xs font-medium text-foreground outline-none hover:bg-surface focus:bg-surface focus:ring-2 focus:ring-primary/25"
              title="Pilih fokus wilayah atau sudut kamera (termasuk Pesisir Utara & Koridor Citarum)"
            >
              <optgroup label="Fokus Wilayah">
                {CAMERA_FOCUS_PRESETS.map((preset) => (
                  <option key={preset.id} value={preset.id}>
                    {preset.shortLabel}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Sudut Kamera">
                <option value="oblique" disabled={!webglSupported}>
                  Miring (3D)
                </option>
                <option value="topdown">Dari Atas (2D)</option>
              </optgroup>
            </select>
          </div>

          <div className="mx-0.5 h-4 w-px bg-border" aria-hidden="true" />

          <div className="flex items-center gap-1 pl-1">
            <MapIcon className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
            <label htmlFor="basemap-select" className="sr-only">
              Pilih peta dasar
            </label>
            <select
              id="basemap-select"
              value={basemapId}
              onChange={(e) => setBasemap(e.target.value as BasemapId)}
              className="h-7 cursor-pointer rounded bg-transparent px-1 text-xs font-medium text-foreground outline-none hover:bg-surface focus:bg-surface focus:ring-2 focus:ring-primary/25"
            >
              {BASEMAP_OPTIONS.map((opt) => (
                <option key={opt.id} value={opt.id}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          {canManageData && (
            <>
              <div className="mx-0.5 h-4 w-px bg-border" aria-hidden="true" />
              <Button
                type="button"
                variant={mapInteractionMode.kind === "create_facility" ? "default" : "ghost"}
                size="sm"
                className="h-7 gap-1.5 px-2 text-xs font-medium"
                onClick={() => {
                  if (mapInteractionMode.kind === "create_facility") {
                    cancelMapInteraction();
                  } else {
                    startCreateFacility();
                  }
                }}
                title="Tambah titik fasilitas penting baru di peta"
              >
                <MapPinPlus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Tambah Fasilitas</span>
              </Button>
            </>
          )}

          {canManageEvents && (
            <>
              <div className="mx-0.5 h-4 w-px bg-border" aria-hidden="true" />
              <Button
                type="button"
                variant={mapInteractionMode.kind === "create_flood_event" ? "default" : "ghost"}
                size="sm"
                className="h-7 gap-1.5 px-2 text-xs font-medium"
                onClick={() => {
                  if (mapInteractionMode.kind === "create_flood_event") {
                    cancelMapInteraction();
                  } else {
                    startCreateFloodEvent();
                  }
                }}
                title="Lapor titik kejadian banjir baru di peta"
              >
                <Droplets className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Lapor Banjir</span>
              </Button>
            </>
          )}

          <div className="mx-0.5 h-4 w-px bg-border" aria-hidden="true" />
          <Button
            type="button"
            variant={replayActive ? "default" : "ghost"}
            size="sm"
            className="h-7 gap-1.5 px-2 text-xs font-medium"
            aria-pressed={replayActive}
            onClick={() => {
              if (replayActive) {
                closeReplay();
              } else {
                openReplay();
              }
            }}
            title="Putar ulang kronologi kejadian banjir historis BPBD & curah hujan (FR-17 Tingkat B)"
          >
            <History className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Replay Historis</span>
          </Button>
        </div>

        <div className="pointer-events-auto flex flex-wrap items-center gap-1.5 rounded-lg border border-border/90 bg-background/95 p-1 shadow-sm backdrop-blur-sm">
          <div
            className="inline-flex rounded-md bg-surface p-0.5"
            role="group"
            aria-label="Mode proyeksi 2D atau 3D"
          >
            <button
              type="button"
              aria-pressed={!is3dMode}
              onClick={() => set3dMode(false, { fromUser: true })}
              className={`rounded px-2 py-0.5 text-xs font-medium transition-colors ${
                !is3dMode
                  ? "bg-primary text-primary-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              2D
            </button>
            <button
              type="button"
              aria-pressed={is3dMode}
              disabled={!webglSupported}
              onClick={() => set3dMode(true, { fromUser: true })}
              title={
                !webglSupported
                  ? "Mode 3D tidak tersedia karena browser tidak mendukung WebGL."
                  : webgl3dFallbackReason
                    ? `${webgl3dFallbackReason} Klik untuk tetap mencoba 3D.`
                    : "Aktifkan mode 3D terrain DEM GLO-30 dan ekstrusi bangunan."
              }
              className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${
                is3dMode
                  ? "bg-primary text-primary-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <Box className="h-3 w-3" aria-hidden="true" />
              3D
            </button>
          </div>

          {is3dMode && (
            <div className="flex items-center gap-2 border-l border-border pl-2 pr-1">
              <label
                htmlFor="terrain-exag"
                className="inline-flex items-center gap-1 text-[11px] text-muted-foreground"
                title="Faktor pembesaran elevasi vertikal (exaggeration)"
              >
                <Mountain className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="sr-only">Exaggeration terrain 3D</span>
              </label>
              <input
                id="terrain-exag"
                type="range"
                min={1}
                max={3}
                step={0.5}
                value={terrainExaggeration}
                onChange={(e) => setTerrainExaggeration(Number(e.target.value))}
                className="h-1 w-14 accent-primary"
              />
              <span className="text-[11px] font-medium text-foreground tabular-nums">
                {terrainExaggeration.toFixed(1)}×
              </span>
              <button
                type="button"
                disabled={basemapId === "osm-raster"}
                onClick={() => setShow3dBuildings(!show3dBuildings)}
                aria-pressed={show3dBuildings && basemapId !== "osm-raster"}
                title={
                  basemapId === "osm-raster"
                    ? "Bangunan 3D basemap memerlukan peta dasar vektor (Positron atau Bright)."
                    : "Tampilkan ekstrusi bangunan 3D (basemap Z >= 14,5 tinggi default 4 m; layer Open Buildings Z >= 13 tinggi default 4,5 m indikatif, bukan LiDAR)."
                }
                className={`inline-flex h-6 items-center gap-1 rounded border px-1.5 text-[11px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${
                  show3dBuildings && basemapId !== "osm-raster"
                    ? "border-primary/40 bg-primary/10 text-primary"
                    : "border-border bg-transparent text-muted-foreground hover:text-foreground"
                }`}
              >
                <Building2 className="h-3 w-3" aria-hidden="true" />
                <span>Bangunan 3D</span>
              </button>
              <span
                className="hidden items-center gap-1 text-[10px] text-muted-foreground xl:inline-flex"
                title={
                  region?.terrain_tile_url
                    ? "Terrain 3D & hillshade dinamis aktif menggunakan DEM 30 m aktif (FABDEM/GLO-30) melalui TiTiler Terrarium."
                    : "Terrain DEM 3D membutuhkan impor COG DEM (N2)."
                }
              >
                <Info className="h-3 w-3" aria-hidden="true" />
                {region?.terrain_tile_url ? "Terrain DEM 30m" : "Terrain belum ada"}
              </span>
            </div>
          )}

          {!rightPanelOpen && (
            <>
              <div className="h-4 w-px bg-border" aria-hidden="true" />
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 gap-1 px-2 text-xs font-medium"
                onClick={() => setRightPanelOpen(true)}
                title="Buka panel metadata & inspector"
              >
                <PanelRightOpen className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
                <span>Detail</span>
              </Button>
            </>
          )}
        </div>
      </div>

      {mapInteractionMode.kind !== "inspect" && (
        <div
          role="status"
          aria-live="polite"
          className="pointer-events-auto flex max-w-xl items-center gap-2 self-start rounded-lg border border-primary/40 bg-background/95 px-3 py-1.5 text-[11px] text-foreground shadow-sm"
        >
          <MapPinPlus className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
          <span className="min-w-0 flex-1 leading-snug">
            {mapInteractionMode.kind === "create_facility"
              ? "Mode tambah fasilitas: klik lokasi di peta untuk meletakkan pin."
              : mapInteractionMode.kind === "move_facility"
                ? "Mode geser titik fasilitas: klik peta atau seret pin biru untuk memperbarui koordinat."
                : mapInteractionMode.kind === "create_flood_event"
                  ? "Mode lapor kejadian banjir: klik lokasi di peta untuk meletakkan titik kejadian."
                  : "Mode geser titik kejadian banjir: klik peta atau seret pin biru untuk memperbarui koordinat."}
          </span>
          <button
            type="button"
            onClick={cancelMapInteraction}
            className="cursor-pointer rounded border border-border bg-surface px-2 py-0.5 text-[11px] font-medium text-foreground hover:bg-accent"
          >
            {mapInteractionMode.kind === "move_facility" ||
            mapInteractionMode.kind === "move_flood_event"
              ? "Selesai"
              : "Batal"}
          </button>
        </div>
      )}

      {webgl3dFallbackReason && !webgl3dBannerDismissed && !is3dMode && (
        <div
          role="status"
          aria-live="polite"
          className="pointer-events-auto flex max-w-2xl flex-wrap items-center gap-2 self-end rounded-lg border border-warning/40 bg-background/95 px-3 py-1.5 text-[11px] text-foreground shadow-sm backdrop-blur-sm"
        >
          <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
          <span className="min-w-0 flex-1 leading-snug">{webgl3dFallbackReason}</span>
          {webglSupported && (
            <button
              type="button"
              onClick={allowWebgl3dOverride}
              className="rounded border border-primary/40 bg-primary/10 px-2 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15"
            >
              Tetap coba 3D
            </button>
          )}
          <button
            type="button"
            onClick={dismissWebgl3dBanner}
            aria-label="Tutup pemberitahuan fallback 2D"
            className="rounded p-0.5 text-muted-foreground hover:bg-surface hover:text-foreground"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}
