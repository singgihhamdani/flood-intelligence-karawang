"use client";

import {
  Box,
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
import { Badge } from "@/components/ui/badge";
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
  const leftPanelOpen = useMapStore((s) => s.leftPanelOpen);
  const rightPanelOpen = useMapStore((s) => s.rightPanelOpen);

  const setBasemap = useMapStore((s) => s.setBasemap);
  const set3dMode = useMapStore((s) => s.set3dMode);
  const setTerrainExaggeration = useMapStore((s) => s.setTerrainExaggeration);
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
    <div className="pointer-events-none absolute inset-x-2 top-2 z-20 flex flex-wrap items-start justify-between gap-2">
      <div className="pointer-events-auto flex flex-wrap items-center gap-1.5 rounded-lg border border-border bg-background/95 p-1.5 shadow-sm backdrop-blur-sm">
        {!leftPanelOpen && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-7 px-2 text-xs"
            onClick={() => setLeftPanelOpen(true)}
            title="Tampilkan panel layer"
          >
            <PanelLeftOpen className="h-3.5 w-3.5" aria-hidden="true" />
            <Layers className="h-3.5 w-3.5" aria-hidden="true" />
            Layer
          </Button>
        )}

        <Button
          type="button"
          variant="outline"
          size="sm"
          className="h-7 px-2 text-xs"
          onClick={() =>
            requestView(
              { bbox: karawangBbox, pitch: is3dMode ? 52 : 0, bearing: is3dMode ? -18 : 0 },
              "karawang",
            )
          }
          title={region?.default_view.note ?? "Reset ke bbox perkiraan Kabupaten Karawang"}
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Reset Karawang</span>
          {region?.default_view.is_approximate !== false && (
            <span className="rounded bg-warning/15 px-1 text-[10px] font-medium text-warning">
              Perkiraan
            </span>
          )}
        </Button>

        <Button
          type="button"
          variant="outline"
          size="sm"
          className="h-7 px-2 text-xs"
          onClick={() =>
            requestView({ bbox: hydroBbox, pitch: is3dMode ? 45 : 0, bearing: 0 }, "citarum")
          }
          title={region?.hydro_view.note ?? "Tampilkan seluruh wilayah hidrologis DAS Citarum"}
        >
          <Compass className="h-3.5 w-3.5" aria-hidden="true" />
          <span>DAS Citarum</span>
        </Button>

        <div className="flex items-center gap-1 border-l border-border pl-1.5">
          <MapIcon className="h-3.5 w-3.5 text-muted-foreground" aria-hidden="true" />
          <label htmlFor="basemap-select" className="sr-only">
            Pilih peta dasar
          </label>
          <select
            id="basemap-select"
            value={basemapId}
            onChange={(e) => setBasemap(e.target.value as BasemapId)}
            className="h-7 rounded border border-border bg-surface px-1.5 text-xs text-foreground outline-none focus:border-primary"
          >
            {BASEMAP_OPTIONS.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="pointer-events-auto flex flex-wrap items-center gap-1.5 rounded-lg border border-border bg-background/95 p-1.5 shadow-sm backdrop-blur-sm">
        <div
          className="inline-flex rounded-md border border-border bg-surface p-0.5"
          role="group"
          aria-label="Mode proyeksi 2D atau 3D"
        >
          <button
            type="button"
            onClick={() => set3dMode(false)}
            className={`rounded px-2 py-0.5 text-xs font-medium transition-colors ${
              !is3dMode
                ? "bg-primary text-primary-foreground"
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
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground"
            }`}
          >
            <Box className="h-3 w-3" aria-hidden="true" />
            3D
          </button>
        </div>

        {is3dMode && (
          <div className="flex flex-wrap items-center gap-2 border-l border-border pl-2">
            <label
              htmlFor="terrain-exag"
              className="inline-flex items-center gap-1 text-[11px] text-muted-foreground"
            >
              <Mountain className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Exag</span>
            </label>
            <input
              id="terrain-exag"
              type="range"
              min={1}
              max={3}
              step={0.5}
              value={terrainExaggeration}
              onChange={(e) => setTerrainExaggeration(Number(e.target.value))}
              className="h-1 w-16 accent-primary"
            />
            <span className="text-[11px] font-medium text-foreground tabular-nums">
              {terrainExaggeration.toFixed(1)}×
            </span>
            <Badge
              variant="secondary"
              className="px-1.5 py-0 text-[10px]"
              title="Terrain DEM 3D dari COG GLO-30 melalui TiTiler terrain-RGB akan aktif pada tahap P2–P3."
            >
              <Info className="h-3 w-3" aria-hidden="true" />
              <span>Terrain DEM aktif di P3</span>
            </Badge>
          </div>
        )}

        {!rightPanelOpen && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="h-7 px-2 text-xs"
            onClick={() => setRightPanelOpen(true)}
            title="Tampilkan metadata & inspector"
          >
            <PanelRightOpen className="h-3.5 w-3.5" aria-hidden="true" />
            Info
          </Button>
        )}
      </div>
    </div>
  );
}
