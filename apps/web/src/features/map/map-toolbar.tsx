"use client";

import {
  Box,
  Building2,
  Compass,
  Info,
  Layers,
  Map as MapIcon,
  Mountain,
  PanelLeftOpen,
  PanelRightOpen,
  RotateCcw,
} from "lucide-react";

import { BASEMAP_OPTIONS } from "@/features/map/basemaps";
import { Button } from "@/components/ui/button";
import type { RegionCurrent } from "@/lib/api/types";
import { useMapStore, type BasemapId } from "@/stores/map-store";

interface MapToolbarProps {
  region: RegionCurrent | undefined;
}

export function MapToolbar({ region }: MapToolbarProps) {
  const basemapId = useMapStore((s) => s.basemapId);
  const is3dMode = useMapStore((s) => s.is3dMode);
  const terrainExaggeration = useMapStore((s) => s.terrainExaggeration);
  const show3dBuildings = useMapStore((s) => s.show3dBuildings);
  const leftPanelOpen = useMapStore((s) => s.leftPanelOpen);
  const rightPanelOpen = useMapStore((s) => s.rightPanelOpen);

  const setBasemap = useMapStore((s) => s.setBasemap);
  const set3dMode = useMapStore((s) => s.set3dMode);
  const setTerrainExaggeration = useMapStore((s) => s.setTerrainExaggeration);
  const setShow3dBuildings = useMapStore((s) => s.setShow3dBuildings);
  const setLeftPanelOpen = useMapStore((s) => s.setLeftPanelOpen);
  const setRightPanelOpen = useMapStore((s) => s.setRightPanelOpen);
  const requestView = useMapStore((s) => s.requestView);

  const karawangBbox: [number, number, number, number] = region?.default_view.bbox ?? [
    107.08, -6.6, 107.65, -5.93,
  ];
  const hydroBbox: [number, number, number, number] = region?.hydro_view.bbox ?? [
    106.95, -7.25, 107.95, -5.85,
  ];

  return (
    <div className="pointer-events-none absolute inset-x-3 top-3 z-20 flex flex-wrap items-center justify-between gap-2">
      <div className="pointer-events-auto flex items-center gap-1 rounded-lg border border-border/90 bg-background/95 p-1 shadow-sm backdrop-blur-sm">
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
          size="sm"
          className="h-7 gap-1.5 px-2 text-xs font-medium"
          onClick={() =>
            requestView(
              { bbox: karawangBbox, pitch: is3dMode ? 52 : 0, bearing: is3dMode ? -18 : 0 },
              "karawang",
            )
          }
          title={region?.default_view.note ?? "Reset ke bbox perkiraan Kabupaten Karawang"}
        >
          <RotateCcw className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>Karawang</span>
          {region?.default_view.is_approximate !== false && (
            <span className="text-[10px] font-normal text-warning">(perkiraan)</span>
          )}
        </Button>

        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-7 gap-1.5 px-2 text-xs font-medium"
          onClick={() =>
            requestView({ bbox: hydroBbox, pitch: is3dMode ? 45 : 0, bearing: 0 }, "citarum")
          }
          title={region?.hydro_view.note ?? "Tampilkan seluruh wilayah hidrologis DAS Citarum"}
        >
          <Compass className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <span>DAS Citarum</span>
        </Button>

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
            className="h-7 cursor-pointer rounded bg-transparent px-1 text-xs font-medium text-foreground outline-none hover:bg-surface focus:bg-surface"
          >
            {BASEMAP_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="pointer-events-auto flex items-center gap-1.5 rounded-lg border border-border/90 bg-background/95 p-1 shadow-sm backdrop-blur-sm">
        <div
          className="inline-flex rounded-md bg-surface p-0.5"
          role="group"
          aria-label="Mode proyeksi 2D atau 3D"
        >
          <button
            type="button"
            onClick={() => set3dMode(false)}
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
            onClick={() => set3dMode(true)}
            className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-xs font-medium transition-colors ${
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
            >
              <Mountain className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="sr-only">Exaggeration</span>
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
                  ? "Bangunan 3D memerlukan peta dasar vektor (Positron atau Bright)."
                  : "Tampilkan ekstrusi bangunan 3D dari OpenFreeMap/OSM (muncul pada zoom >= 14.5; tinggi default indikatif bila belum bertag di OSM)."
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
                  ? "Terrain 3D & hillshade dinamis aktif menggunakan DEM Copernicus GLO-30 (30 m) melalui TiTiler Terrarium."
                  : "Terrain DEM 3D membutuhkan impor COG GLO-30 (N2)."
              }
            >
              <Info className="h-3 w-3" aria-hidden="true" />
              {region?.terrain_tile_url ? "Terrain GLO-30" : "Terrain belum ada"}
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
  );
}
